import unittest

from tests.server_case import ServerCase


class SearchTest(ServerCase):
    def test_whistle_change_searches_again(self):
        self.start()
        self.draw_lines()
        self.assertEqual(len(self.wait_search()["candidati"]), 6)
        self.mark("fischi_esclusi", "giro1", [1])
        self.mark("fischi_esclusi", "giro1", [])
        self.assertEqual(len(self.wait_search()["candidati"]), 6)

    def test_line_redrawn_during_search(self):
        self.start()
        self.draw_lines()
        self.mark("linee", "giro1/A", [{"da_fischio": 0, "punti": [[322, 350], [322, 10]]}])
        self.assertEqual(len(self.wait_search()["candidati"]), 6)


if __name__ == "__main__":
    unittest.main()
