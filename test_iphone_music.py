import unittest
from types import SimpleNamespace

from iphone_music import playlist_plan


class PlanTests(unittest.TestCase):
    def test_folder_and_chosen_playlists_merge_ignoring_case(self):
        a, b = SimpleNamespace(), SimpleNamespace()
        self.assertEqual(playlist_plan([(a, 'Quran'), (b, None)], 'quran'), {'Quran': [a, b]})
        self.assertEqual(playlist_plan([(a, 'Quran'), (b, None)], None), {'Quran': [a]})
        self.assertEqual(playlist_plan([(a, 'Quran'), (b, None)], 'New'), {'Quran': [a], 'New': [a, b]})


if __name__ == '__main__':
    unittest.main()
