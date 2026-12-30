import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from crono.detect import find_crossing
from crono.media import probe, read_strip
from tests.fake import make_video

CASES = {  # nome: (fps, passaggi, sfarfallio)
    "f30": (30, [2.0], 0), "f60": (60, [2.0], 0), "f120": (120, [2.0], 0),
    "none": (60, [], 0.25), "flicker": (120, [2.0], 0.25), "two": (60, [1.0, 3.0], 0),
}


class CrossingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)

        def build(item):
            name, (fps, crossings, flicker) = item
            path = Path(cls.tmp.name) / f"{name}.mov"
            make_video(path, fps, 4, crossings=crossings, flicker=flicker, audio=False)
            v = probe(path)
            return name, (v, read_strip(v, 0, len(v.times), 0.5))
        with ThreadPoolExecutor(4) as pool:
            cls.data = dict(pool.map(build, CASES.items()))

    def assertFound(self, name, crossing):
        v, strip = self.data[name]
        found = find_crossing(strip)
        self.assertIsNotNone(found, name)
        self.assertLessEqual(abs(found - int(np.searchsorted(v.times, crossing))), 3, name)

    def test_finds_crossing(self):
        for name in ("f30", "f60", "f120"):
            self.assertFound(name, 2.0)

    def test_flicker_is_not_a_runner(self):
        self.assertIsNone(find_crossing(self.data["none"][1]))

    def test_runner_under_flicker(self):
        self.assertFound("flicker", 2.0)

    def test_first_of_two_passages(self):
        self.assertFound("two", 1.0)

    def test_empty_strip(self):
        self.assertIsNone(find_crossing(np.zeros((0, 90, 24), np.uint8)))


if __name__ == "__main__":
    unittest.main()
