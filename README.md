# iPhone Music for Windows

One Windows app to import music to an iPhone and export it back, over USB, keeping artwork, tags, playlists and file dates. It works independently of iTunes sync and 3uTools.

**Experimental:** importing writes to the iPhone Music library through an undocumented sync protocol. Keep a backup of your music and try a few songs first. Not affiliated with Apple.

## Build the EXE

Needs Python 3.11+ with Tkinter, FFmpeg (`choco install ffmpeg`) and the Apple Mobile Device USB driver (installed by iTunes or Apple Devices).

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
.\build.ps1
```

The result is `dist\iPhoneMusic\iPhoneMusic.exe`, with FFmpeg bundled. Keep the whole `iPhoneMusic` folder together. To run without building: `.\.venv\Scripts\python.exe iphone_music.py`.

## Import

1. Connect and unlock the iPhone and trust the computer.
2. Drag songs or folders onto the window, or use **Add files** / **Add folder**.
3. Optionally pick a playlist under **Add to playlist**, or type a new name.
4. Press **Import**.

- The song's **file creation date** becomes its Date Added on the phone. Newest ends up on top, also inside playlists, where songs already there keep their relative order.
- Files under a `Playlists\<name>\` folder also go into playlist `<name>`, created if missing.
- MP3 and AAC (.m4a) are copied byte for byte. Other formats (FLAC, WAV, Opus, OGG, WMA, WebM, ...) are converted to AAC 256 kbps copies; originals are not changed.
- Missing titles come from the file name. Ambiguous artist or album groups are resolved automatically; the phone may show its own spelling of an artist.
- A file that cannot be read is skipped and listed at the end; the rest still import.
- Songs this app already imported are not sent twice, so adding one to a playlist later is just dropping it again with the playlist selected. Songs put on the phone by other tools are not recognised and would be copied again.
- After a disconnect, reconnect and press **Import** again. The app checks what reached the phone and continues.

## Export

Choose the iPhone, a folder and **Export**. Songs are saved with tags, phone artwork and original dates into `Playlists\<name>` and `All the rest`, with M3U8 playlist files and a report. Protected or subscription tracks and songs that are not stored on the phone are not exported. Drop the exported folder on the Import tab to restore it to another iPhone. Playlists are ordered by date, not by a hand-arranged order.

## Where data is kept

`%LOCALAPPDATA%\iPhoneMusic` holds the import history (`direct_import_history.sqlite`), converted copies and `app.log`. Keep the history file. To protect a phone from ever being written to, put its UDID on a line in `read_only_phones.txt` there.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -p "test_*.py"
```

The tests use synthetic files and a fake phone; they do not prove compatibility with a particular device. AirTraffic signing includes MIT-licensed work from rustunes; see `tests-fixtures/rustunes-LICENSE.txt`.
