#!/usr/bin/env python3
"""One Windows window to import music to an iPhone and export it back."""
import asyncio
import json
import os
import queue
import sys
import threading
import traceback
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'iPhoneMusic'
JOURNAL = DATA_DIR / 'direct_import_history.sqlite'
DATA_DIR.mkdir(parents=True, exist_ok=True)
if getattr(sys, 'frozen', False):
    os.environ['PATH'] = str(Path(sys._MEIPASS) / 'bin') + os.pathsep + os.environ.get('PATH', '')
if sys.stdout is None:  # windowed EXE: libraries still expect a stream
    sys.stdout = sys.stderr = open(DATA_DIR / 'app.log', 'a', encoding='utf-8', buffering=1)

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinterdnd2 import DND_FILES, TkinterDnD

import direct_phone
import ordered_transfer
import rebuild_music
from automatic_playlists import match_playlist
from direct_adapter import DirectAdapter
from direct_lock import locked_phone
from music_importer import _song, newest_first
from prepare_files import AUDIO, gather, playlist_of, prepare

NO_PLAYLIST = '(All Music only)'


def read_only_phones():
    """Serials listed here are never written to, e.g. the phone you export from."""
    path = DATA_DIR / 'read_only_phones.txt'
    return set(path.read_text(encoding='utf-8').split()) if path.is_file() else set()


def playlist_plan(prepared, chosen):
    """Map playlist name to songs: folder names plus the one picked in the window."""
    plan = {}
    for song, folder in prepared:
        for name in {n.casefold(): n for n in (chosen, folder) if n}.values():
            key = next((k for k in plan if k.casefold() == name.casefold()), name)
            plan.setdefault(key, []).append(song)
    return plan


async def import_songs(serial, songs, plan, progress, stop, batch, workers):
    async with locked_phone(serial) as (client, afc):
        adapter = DirectAdapter(serial, client, afc, metadata_workers=workers,
                                readback_workers=min(workers, 8))
        try:
            data, wal = await direct_phone.stable_capture(await adapter.work_afc())
            catalog = direct_phone.parse_catalog(data, wal)
            automatic = [(name, members, str(match.id) if (match := match_playlist(catalog, name)) else None)
                         for name, members in plan.items()]
            return await ordered_transfer.run(
                adapter, serial, songs, [], JOURNAL, progress, stop, batch_size=batch,
                automatic_playlists=automatic, hash_workers=workers, verify_known=False)
        finally:
            await adapter.close()


class App:
    def __init__(self, root):
        self.root = root
        self.messages = queue.Queue()
        self.stop_event = threading.Event()
        self.busy = False
        self.polling = False
        self.phones = {}
        self.files = {}  # path -> (Song, playlist folder)
        self.output = None
        root.title('iPhone Music')
        root.minsize(820, 640)
        root.protocol('WM_DELETE_WINDOW', self.close)

        outer = ttk.Frame(root, padding=14)
        outer.pack(fill='both', expand=True)
        top = ttk.Frame(outer)
        top.pack(fill='x')
        ttk.Label(top, text='iPhone').pack(side='left', padx=(0, 8))
        self.phone = tk.StringVar()
        self.phone_box = ttk.Combobox(top, textvariable=self.phone, state='readonly')
        self.phone_box.pack(side='left', fill='x', expand=True)
        self.phone_box.bind('<<ComboboxSelected>>', lambda _e: self.load_playlists())
        tabs = self.tabs = ttk.Notebook(outer)
        tabs.pack(fill='both', expand=True, pady=10)
        self.build_import(tabs)
        self.build_export(tabs)

        self.bar = ttk.Progressbar(outer)
        self.bar.pack(fill='x')
        self.status = tk.StringVar(value='Connect and unlock your iPhone.')
        ttk.Label(outer, textvariable=self.status, wraplength=780).pack(anchor='w', pady=(6, 0))

        root.drop_target_register(DND_FILES)
        root.dnd_bind('<<Drop>>', lambda e: self.add(root.tk.splitlist(e.data)))
        self.poll_phones()
        self.poll()

    def build_import(self, tabs):
        page = ttk.Frame(tabs, padding=10)
        tabs.add(page, text='Import to iPhone')
        bar = ttk.Frame(page)
        bar.pack(fill='x')
        ttk.Button(bar, text='Add files…', command=lambda: self.add(filedialog.askopenfilenames(
            filetypes=[('Music', ' '.join('*' + s for s in sorted(AUDIO)))]))).pack(side='left')
        ttk.Button(bar, text='Add folder…', command=lambda: self.add(
            [filedialog.askdirectory(mustexist=True)])).pack(side='left', padx=6)
        ttk.Button(bar, text='Remove selected', command=self.remove).pack(side='left')
        ttk.Button(bar, text='Clear', command=self.clear).pack(side='left', padx=6)
        ttk.Label(page, text='Drag music files or folders anywhere onto this window. '
                             'Newest file date ends up on top.').pack(anchor='w', pady=6)
        box = ttk.Frame(page)
        box.pack(fill='both', expand=True)
        self.table = ttk.Treeview(box, columns=('title', 'artist', 'date', 'playlist'), show='headings')
        for key, label, width in (('title', 'Title', 330), ('artist', 'Artist', 180),
                                  ('date', 'File date', 130), ('playlist', 'Folder playlist', 110)):
            self.table.heading(key, text=label)
            self.table.column(key, width=width)
        scroll = ttk.Scrollbar(box, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.table.pack(fill='both', expand=True)
        row = ttk.Frame(page)
        row.pack(fill='x', pady=(8, 0))
        ttk.Label(row, text='Add to playlist').pack(side='left', padx=(0, 8))
        self.playlist = tk.StringVar(value=NO_PLAYLIST)
        self.playlist_box = ttk.Combobox(row, textvariable=self.playlist, values=[NO_PLAYLIST], width=32)
        self.playlist_box.pack(side='left')
        ttk.Label(row, text='pick one, or type a new name').pack(side='left', padx=8)
        row = ttk.Frame(page)
        row.pack(fill='x', pady=(8, 0))
        self.import_button = ttk.Button(row, text='Import', command=self.start_import)
        self.import_button.pack(side='left')
        self.stop_button = ttk.Button(row, text='Stop', command=self.stop, state='disabled')
        self.stop_button.pack(side='left', padx=6)
        self.batch, self.workers = tk.IntVar(value=100), tk.IntVar(value=16)
        for label, variable, top in (('Workers', self.workers, 16), ('Songs per batch', self.batch, 100)):
            ttk.Spinbox(row, from_=1, to=top, width=4, textvariable=variable).pack(side='right')
            ttk.Label(row, text=label).pack(side='right', padx=(10, 4))

    def build_export(self, tabs):
        page = ttk.Frame(tabs, padding=10)
        tabs.add(page, text='Export from iPhone')
        page.columnconfigure(1, weight=1)
        ttk.Label(page, text='Save to').grid(row=0, column=0, padx=(0, 8))
        self.folder = tk.StringVar(value=str(Path.home() / 'Music' / 'iPhone Export'))
        ttk.Entry(page, textvariable=self.folder).grid(row=0, column=1, sticky='ew')
        ttk.Button(page, text='Browse', command=lambda: self.folder.set(
            filedialog.askdirectory() or self.folder.get())).grid(row=0, column=2, padx=(8, 0))
        ttk.Label(page, wraplength=740, justify='left', text=
                  'Copies the phone\'s music with tags, artwork and original dates into '
                  '"Playlists\\<name>" and "All the rest". Songs already saved there are skipped. '
                  'To import that folder to another iPhone, drop it on the Import tab. '
                  'The phone is only read.').grid(row=1, column=0, columnspan=3, sticky='w', pady=10)
        row = ttk.Frame(page)
        row.grid(row=2, column=0, columnspan=3, sticky='w')
        self.export_button = ttk.Button(row, text='Export', command=self.start_export)
        self.export_button.pack(side='left')
        self.export_stop = ttk.Button(row, text='Stop', command=self.stop, state='disabled')
        self.export_stop.pack(side='left', padx=6)
        ttk.Button(row, text='Open folder', command=self.open_folder).pack(side='left')

    # -- files ---------------------------------------------------------
    def add(self, items):
        items = [item for item in items if item]
        if not items or self.busy:
            return
        self.tabs.select(0)
        self.status.set('Reading files…')
        def work():
            added = {}
            for path in gather(items):
                try:
                    added[path] = (_song(path), playlist_of(path))
                except OSError:
                    pass
            self.messages.put(('added', added))
        threading.Thread(target=work, daemon=True).start()

    def remove(self):
        if not self.busy:
            for item in self.table.selection():
                self.files.pop(Path(item), None)
            self.show()

    def clear(self):
        if not self.busy:
            self.files = {}
            self.show()

    def show(self):
        self.table.delete(*self.table.get_children())
        folders = {song.path: folder for song, folder in self.files.values()}
        for song in newest_first([song for song, _ in self.files.values()]):
            when = datetime.fromtimestamp(song.file_date_ns / 1e9).strftime('%Y-%m-%d %H:%M')
            self.table.insert('', 'end', iid=str(song.path),
                              values=(song.title, song.artist, when, folders[song.path] or ''))
        self.status.set(f'{len(self.files):,} songs ready.')

    # -- phones --------------------------------------------------------
    def poll_phones(self):
        if not self.busy and not self.polling:
            self.polling = True
            def work():
                try:
                    self.messages.put(('phones', asyncio.run(direct_phone.devices())))
                except Exception as exc:
                    self.messages.put(('phone_error', str(exc)))
            threading.Thread(target=work, daemon=True).start()
        self.root.after(4000, self.poll_phones)

    def serial(self):
        return self.phones.get(self.phone.get())

    def load_playlists(self):
        serial = self.serial()
        if not serial:
            return
        def work():
            try:
                catalog = asyncio.run(direct_phone.read_catalog(serial))
                self.messages.put(('playlists', (serial, [p.name for p in catalog.playlists])))
            except Exception as exc:
                self.messages.put(('status', f'Could not read playlists: {exc}'))
        threading.Thread(target=work, daemon=True).start()

    # -- jobs ----------------------------------------------------------
    def set_busy(self, busy):
        self.busy = busy
        for button in (self.import_button, self.export_button):
            button.config(state='disabled' if busy else 'normal')
        for button in (self.stop_button, self.export_stop):
            button.config(state='normal' if busy else 'disabled')

    def stop(self):
        self.stop_event.set()
        self.status.set('Stopping after the current batch…')

    def start_job(self, job):
        self.stop_event.clear()
        self.set_busy(True)
        self.bar.config(value=0)
        def work():
            try:
                self.messages.put(('done', job()))
            except Exception as exc:
                traceback.print_exc()
                self.messages.put(('error', str(exc) or type(exc).__name__))
        threading.Thread(target=work, daemon=True).start()

    def start_import(self):
        serial = self.serial()
        chosen = self.playlist.get().strip()
        chosen = None if chosen in ('', NO_PLAYLIST) else chosen
        try:
            batch, workers = self.batch.get(), self.workers.get()
            if not (1 <= batch <= 100 and 1 <= workers <= 16):
                raise ValueError
        except (ValueError, tk.TclError):
            return messagebox.showerror('Settings', 'Workers: 1 to 16. Songs per batch: 1 to 100.')
        if not serial:
            return messagebox.showerror('No iPhone', 'Connect, unlock and trust the iPhone, then select it.')
        if serial in read_only_phones():
            return messagebox.showerror('Read-only phone', 'This phone is marked export only. Select another one.')
        if not self.files:
            return messagebox.showerror('No music', 'Drop some music on the window first.')
        paths = list(self.files)
        def job():
            prepared, skipped = [], []
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(prepare, path, DATA_DIR / 'converted'): path for path in paths}
                for count, future in enumerate(as_completed(futures), 1):
                    try:
                        prepared.append(future.result())
                    except Exception as exc:
                        skipped.append(f'{futures[future].name}: {exc}')
                    self.messages.put(('progress', (count, len(paths), 'Checking files')))
            if self.stop_event.is_set() or not prepared:
                return {'text': 'Nothing was imported.', 'skipped': skipped}
            songs = list({song.path: song for song, _ in prepared}.values())
            labels = {'checking_local': 'Reading files', 'preparing_batch': 'Preparing',
                      'uploading': 'Uploading', 'verified': 'Verified', 'playlist': 'Updating playlist'}
            def progress(phase, index, total, name):
                self.messages.put(('progress', (index, total, f'{labels.get(phase, "Checking the phone")}: {name}')))
            result = asyncio.run(import_songs(serial, songs, playlist_plan(prepared, chosen),
                                              progress, self.stop_event, batch, workers))
            done = f"{result['uploaded_or_verified']:,} songs are on the phone."
            return {'text': ('Stopped. ' if result['stopped'] else 'Finished. ') + done, 'skipped': skipped}
        self.start_job(job)

    def start_export(self):
        serial = self.serial()
        if not serial:
            return messagebox.showerror('No iPhone', 'Connect, unlock and trust the iPhone, then select it.')
        self.output = output = Path(self.folder.get()).expanduser().resolve()
        def job():
            def log(line):
                print(line)
                if line.startswith('PROGRESS '):
                    data = json.loads(line[9:])
                    done = data['completed'] + data['failed']
                    self.messages.put(('progress', (done, data['total'],
                                       f"Exporting ({data['failed']} failed)")))
            failed = asyncio.run(rebuild_music.rebuild(Namespace(
                serial=serial, out=str(output), original=str(DATA_DIR / 'no-previous-export'),
                jobs=4, limit=None, only_playlist=None, no_protected_copy=True,
                log=log, stop=self.stop_event)))
            text = 'Stopped. ' if self.stop_event.is_set() else 'Export finished. '
            if failed:
                text += 'Some songs failed; see the newest _rebuild_report file in the folder.'
            return {'text': text + f' Saved in {output}', 'skipped': []}
        self.start_job(job)

    def open_folder(self):
        path = self.output or Path(self.folder.get())
        if path.is_dir():
            os.startfile(path)

    # -- events --------------------------------------------------------
    def poll(self):
        while not self.messages.empty():
            kind, value = self.messages.get()
            if kind == 'added':
                self.files.update(value)
                self.show()
            elif kind == 'phones':
                self.polling = False
                previous = self.serial()
                phones = {f'{d.name}  ·  {d.model}, iOS {d.ios}  ·  …{d.serial[-6:]}': d.serial for d in value}
                if phones != self.phones:
                    self.phones = phones
                    self.phone_box['values'] = list(phones)
                    keep = next((k for k, v in phones.items() if v == previous), None)
                    writable = [k for k, v in phones.items() if v not in read_only_phones()]
                    self.phone.set(keep or (writable[0] if len(writable) == 1 else ''))
                    self.load_playlists()
                    if not self.busy:
                        self.status.set('iPhone connected.' if phones else 'Connect and unlock your iPhone.')
            elif kind == 'phone_error':
                self.polling = False
                if not self.busy:
                    self.status.set('Cannot see the iPhone: ' + value)
            elif kind == 'playlists':
                serial, names = value
                if serial == self.serial():
                    self.playlist_box['values'] = [NO_PLAYLIST, *names]
            elif kind == 'status':
                self.status.set(value)
            elif kind == 'progress':
                done, total, label = value
                self.bar.config(maximum=max(total, 1), value=done)
                self.status.set(f'{done:,} of {total:,} · {label}')
            elif kind == 'done':
                self.set_busy(False)
                self.status.set(value['text'])
                if value['skipped']:
                    messagebox.showwarning('Some files were skipped', '\n'.join(value['skipped'][:15]))
                self.load_playlists()
            elif kind == 'error':
                self.set_busy(False)
                self.status.set(value)
                messagebox.showerror('Stopped', value + '\n\nReconnect the phone and press the button again; '
                                     'it continues where it left off.')
        self.root.after(100, self.poll)

    def close(self):
        if not self.busy:
            self.root.destroy()
        elif messagebox.askyesno('Still working', 'Stop after the current batch? Close the window once it stops.'):
            self.stop()


def main():
    if os.name == 'nt':
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # crisp text on scaled displays
    root = TkinterDnD.Tk()
    scale = root.winfo_fpixels('1i') / 96
    ttk.Style().configure('Treeview', rowheight=round(22 * scale))
    app = App(root)
    root.geometry(f'{round(880 * scale)}x{round(660 * scale)}')
    if '--selftest' in sys.argv:  # used by the build script on the packaged EXE
        import subprocess
        import tempfile
        def run():
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'selftest.flac'
                subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=1', str(source)],
                               check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                root.tk.call('package', 'present', 'tkdnd')  # drag and drop was bundled
                song, _ = prepare(source, Path(tmp) / 'cache')
                Path(sys.argv[-1]).write_text('ok ' + song.path.suffix, encoding='utf-8')
        def finish():
            try:
                run()
            except Exception:
                Path(sys.argv[-1]).write_text(traceback.format_exc(), encoding='utf-8')
            root.destroy()
        root.after(500, finish)
    root.mainloop()


if __name__ == '__main__':
    main()
