"""Turn whatever was dropped on the app into songs the phone accepts."""
import hashlib
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path

from complete_metadata import set_file_times
from direct_audio import NO_WINDOW, AudioError, inspect
from music_importer import _song, file_date_ns
from track_operation_preview import insert_preview

AUDIO = {'.mp3', '.m4a', '.aac', '.wav', '.aif', '.aiff', '.flac', '.ogg', '.opus',
         '.wma', '.webm', '.mp4'}


def playlist_of(path):
    """A file under .../Playlists/<name>/ belongs to that playlist."""
    folders = path.parts[:-1]
    for index in range(len(folders) - 2, -1, -1):
        if folders[index].casefold() == 'playlists':
            return folders[index + 1]
    return None


def gather(items):
    """Expand dropped files and folders to unique audio paths."""
    found = {}
    for item in map(Path, items):
        for path in (sorted(item.rglob('*')) if item.is_dir() else [item]):
            if path.is_file() and path.suffix.lower() in AUDIO and not path.name.startswith('.'):
                found[path.resolve()] = None
    return list(found)


def check(path):
    """Raise if the phone insert cannot be built for this file."""
    source = inspect(path)
    insert_preview(source, database_id=1, library_id=2, anchor=1, track_id=3, album_id=4,
                   artist_id=5, artwork_id=100 if source.cover else None,
                   timestamp=datetime.now(timezone.utc))


def convert(path, cache):
    """Make an AAC copy that keeps the tags, cover and file dates."""
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    target = Path(cache) / digest.hexdigest()[:16] / (path.stem + '.m4a')
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(f'part{threading.get_ident()}.m4a')
        base = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(path), '-map', '0:a:0']
        encode = ['-c:a', 'aac', '-b:a', '256k', '-ac', '2', '-map_metadata', '0',
                  '-map_metadata', '0:s:a:0', str(part)]
        cover = ['-map', '0:v:0?', '-c:v', 'copy', '-disposition:v:0', 'attached_pic']
        # A real video stream cannot be kept as a cover; retry without it.
        for extra in ([] if path.suffix.lower() in ('.mp4', '.webm') else [cover]) + [[]]:
            result = subprocess.run(base + extra + encode, capture_output=True, timeout=1800,
                                    creationflags=NO_WINDOW)
            if result.returncode == 0:
                break
        else:
            part.unlink(missing_ok=True)
            raise AudioError(result.stderr.decode('utf-8', 'replace').strip()[-300:])
        part.replace(target)
    stat = path.stat()
    set_file_times(target, file_date_ns(path) / 1e9, stat.st_mtime)
    return target


def prepare(path, cache):
    """Return (Song, playlist name) ready for upload, converting if needed."""
    playlist = playlist_of(path)
    try:
        check(path)
    except (AudioError, ValueError):
        path = convert(path, cache)
        check(path)
    return _song(path), playlist
