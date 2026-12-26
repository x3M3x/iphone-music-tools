import subprocess
import tempfile
import unittest
from pathlib import Path

from direct_audio import inspect
from music_importer import file_date_ns
from prepare_files import gather, playlist_of, prepare


class PrepareTests(unittest.TestCase):
    def test_playlist_comes_from_the_folder_under_playlists(self):
        self.assertEqual(playlist_of(Path('x/Playlists/Quran/a.mp3')), 'Quran')
        self.assertIsNone(playlist_of(Path('x/Playlists/a.mp3')))
        self.assertIsNone(playlist_of(Path('x/All the rest/a.mp3')))

    def test_unsupported_formats_are_converted_keeping_tags_and_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            for suffix in ('.flac', '.ogg'):
                source = Path(tmp) / ('song' + suffix)
                subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=1',
                                '-metadata', 'artist=A', '-metadata', 'title=T', str(source)], check=True)
                song, playlist = prepare(source, Path(tmp) / 'cache')
                self.assertEqual((song.title, song.artist, song.path.suffix), ('T', 'A', '.m4a'))
                self.assertEqual(file_date_ns(song.path) // 10**9, file_date_ns(source) // 10**9)

    def test_untagged_file_uses_its_name_as_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'eye of ra.mp3'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=1',
                            str(source)], check=True)
            self.assertEqual(inspect(prepare(source, tmp)[0].path).title, 'eye of ra')
            self.assertEqual(gather([tmp, source]), [source.resolve()])


if __name__ == '__main__':
    unittest.main()
