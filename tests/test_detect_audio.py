import unittest

import numpy as np

from crono.detect import align, envelope, find_claps, find_whistles
from tests.fake import whistle_audio

TIMES = [5 + 9.0 * i for i in range(14)]
DELAY = 3.217 + 0.1285


def audio(duration=135, **kw):
    return whistle_audio(duration, **kw)[::3]  # 48 -> 16 kHz


class WhistleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = envelope(audio(whistles=TIMES))

    def test_finds_14_groups_and_ignores_long_blasts(self):
        found = find_whistles(envelope(audio(whistles=TIMES, blasts=(9.5, 54.5, 99.8))))
        self.assertEqual(len(found), 14)
        self.assertLess(max(abs(a - b) for a, b in zip(found, TIMES)), 0.003)

    def test_silence_has_no_whistles(self):
        self.assertEqual(find_whistles(envelope(audio(30))), [])
        self.assertEqual(find_whistles(envelope(np.zeros(16000, np.float32))), [])

    def test_align_weak_whistle(self):
        other = envelope(audio(whistles=[t + DELAY for t in TIMES], noise=0.02, gain=0.02, seed=2))
        got = align(self.ref, other, TIMES)
        self.assertLess(max(abs(g - t - DELAY) for g, t in zip(got, TIMES)), 0.0015)

    def test_align_when_other_phone_started_later(self):
        other = envelope(audio(whistles=[t - 4.0 for t in TIMES], seed=2))
        got = align(self.ref, other, TIMES)
        self.assertLess(max(abs(g - t + 4.0) for g, t in zip(got, TIMES)), 0.0015)

    def test_align_without_whistle_returns_none(self):
        noise = envelope(audio(noise=0.02, seed=3))
        self.assertEqual(align(self.ref, noise, TIMES), [None] * 14)

    def test_align_recording_stopped_early(self):
        full = audio(whistles=[t + DELAY for t in TIMES], seed=2)
        got = align(self.ref, envelope(full[:int(16000 * (TIMES[6] + DELAY + 5))]), TIMES)
        self.assertTrue(all(x is not None for x in got[:7]))
        self.assertEqual(got[7:], [None] * 7)

    def test_one_common_whistle_prefers_phones_started_together(self):
        # il secondo fischio è più forte, ma l'altro telefono ha registrato solo il primo
        ref = audio(60, whistles=[8.0], gain=0.3) + audio(60, whistles=[38.0], gain=0.6, seed=2)
        other = envelope(audio(20, whistles=[8.0 + DELAY], seed=3))
        got = align(envelope(ref), other, [8.0, 38.0])
        self.assertAlmostEqual(got[0], 8.0 + DELAY, delta=0.0015)
        self.assertIsNone(got[1])

    def test_finds_ten_claps(self):
        times = [1.0 + i for i in range(10)]
        claps = find_claps(audio(12, claps=times))
        self.assertEqual(len(claps), 10)
        self.assertLess(max(abs(a - b) for a, b in zip(claps, times)), 0.002)


if __name__ == "__main__":
    unittest.main()
