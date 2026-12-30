import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np

from crono.media import (MediaError, extract_frames, frame_size, probe, read_audio, read_strip,
                         save_photo)
from tests.fake import ffmpeg, make_numbered, make_video, read_gray, read_number, runner_x


class MediaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        for fps in (30, 60, 120):
            make_video(cls.dir / f"v{fps}.mov", fps, 3, crossings=[1.5], whistles=[2.0])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_probe(self):
        v = probe(self.dir / "v60.mov")
        self.assertAlmostEqual(v.fps, 60, places=2)
        self.assertAlmostEqual(v.duration, 3, places=2)
        self.assertAlmostEqual(v.audio_duration, 3, delta=0.05)
        self.assertEqual(len(v.times), 180)

    def test_late_audio_keeps_its_time(self):
        path = self.dir / "late.mov"
        make_video(path, 30, 3, whistles=[2.0], audio_start=0.080)
        first = np.argmax(np.abs(read_audio(path)) > 0.2) / 16000
        self.assertAlmostEqual(first, 2.080, delta=0.003)

    def test_frame_index_matches_time(self):
        for fps in (30, 60, 120):
            v = probe(self.dir / f"v{fps}.mov")
            i0 = int(np.searchsorted(v.times, 1.5)) - 2
            shots = extract_frames(v, i0, 5, self.dir / f"f{fps}")
            self.assertEqual([p.name for p in shots], [f"{i:06d}.jpg" for i in range(i0, i0 + 5)])
            for i, shot in zip(range(i0, i0 + 5), shots):
                columns = np.flatnonzero(read_gray(shot)[180] > 160)
                self.assertAlmostEqual(columns.mean() + 0.5, runner_x(v.times[i], 1.5), delta=2)

    def test_every_seek_lands_on_the_right_frame(self):
        codecs = {
            "x265": ("-c:v", "libx265", "-x265-params", "log-level=error:open-gop=1:keyint=30:bframes=4",
                     "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1"),
            "vt": ("-c:v", "hevc_videotoolbox", "-profile:v", "main10", "-pix_fmt", "p010le", "-tag:v", "hvc1", "-g", "30", "-bf", "2"),
            "vfr": ("-vf", "setpts='(N+0.35*mod(N*7,3)/3)/120/TB'", "-fps_mode", "vfr", "-enc_time_base", "1/90000",
                    "-video_track_timescale", "90000", "-c:v", "libx264", "-g", "30", "-bf", "2", "-pix_fmt", "yuv420p"),
        }
        for name, codec in codecs.items():
            path = self.dir / f"{name}.mov"
            make_numbered(path, 110, 120, *codec)
            v = probe(path)
            self.assertEqual(len(v.times), 110)
            for first in (0, 1, 26, 28, 29, 30, 31, 57, 59, 88, 107):
                got = [read_number(read_gray(p)) for p in extract_frames(v, first, 3, self.dir / f"{name}{first}")]
                self.assertEqual(got, [first, first + 1, first + 2], (name, first))

    def test_first_and_last_frames(self):
        v = probe(self.dir / "v30.mov")
        self.assertEqual(len(extract_frames(v, 0, 2, self.dir / "edge")), 2)
        self.assertEqual(len(extract_frames(v, 88, 10, self.dir / "edge")), 2)
        with self.assertRaises(MediaError):
            extract_frames(v, 90, 1, self.dir / "edge")

    def test_rotated_video_uses_one_orientation(self):
        path = self.dir / "rot.mov"
        ffmpeg("-display_rotation", "90", "-i", self.dir / "v30.mov", "-c", "copy", path)
        v = probe(path)
        self.assertEqual(read_gray(extract_frames(v, 0, 1, self.dir / "rot")[0]).shape, (640, 360))
        self.assertEqual(read_strip(v, 0, 3, 0.5).shape, (3, 90, 24))
        self.assertEqual(frame_size(v), (360, 640))

    def test_strip_follows_requested_column(self):
        v = probe(self.dir / "v60.mov")
        i = int(np.searchsorted(v.times, 1.5))
        self.assertGreater(read_strip(v, i, 1, 0.5)[0, 45].mean(), 180)
        self.assertLess(read_strip(v, i, 1, 0.2)[0, 45].mean(), 120)
        self.assertEqual(read_strip(v, 178, 10, 1.0).shape, (2, 90, 24))

    def test_photo_has_red_line(self):
        v = probe(self.dir / "v30.mov")
        out = self.dir / "photo.jpg"
        save_photo(v, 10, ((300, 350), (320, 10)), out)
        rgb = np.frombuffer(ffmpeg("-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"), np.uint8).reshape(360, 640, 3)
        r, g, _ = rgb[180, 310].astype(int)
        self.assertGreater(r - g, 80)

    def test_missing_audio(self):
        make_video(self.dir / "mute.mov", 30, 1, audio=False)
        self.assertEqual(probe(self.dir / "mute.mov").audio_duration, 0)

    def test_not_a_video(self):
        path = self.dir / "note.mov"
        path.write_text("ciao")
        with self.assertRaisesRegex(MediaError, "note.mov"):
            probe(path)

    def test_original_is_untouched(self):
        path = self.dir / "v30.mov"
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        v = probe(path)
        read_audio(path)
        extract_frames(v, 0, 3, self.dir / "hash")
        read_strip(v, 0, 3, 0.5)
        save_photo(v, 0, ((300, 350), (300, 10)), self.dir / "hash.jpg")
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)


if __name__ == "__main__":
    unittest.main()
