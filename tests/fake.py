"""Video finti con tempi noti: un rettangolo che corre, tre fischi, battiti di mani."""
import subprocess
from pathlib import Path

import numpy as np

from crono.timing import speed_of_sound

SR = 48000
W, H = 640, 360


def ffmpeg(*args, data=None) -> bytes:
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)],
                          input=data, check=True, capture_output=True).stdout


def runner_x(t: float, crossing: float) -> float:
    return 320 + 800 * (t - crossing)


def whistle_audio(duration, whistles=(), noise=0.01, gain=0.5, blasts=(), claps=(), seed=1):
    """Audio a 48 kHz. blasts = fischi singoli lunghi, claps = colpi secchi."""
    rng = np.random.default_rng(seed)
    s = rng.normal(0, noise, int(duration * SR))

    def cut(start, length):
        """Campioni tra start e start+length: indici e secondi dall'inizio del suono."""
        i = np.arange(max(0, int(np.ceil(start * SR))), min(s.size, int(np.ceil((start + length) * SR))))
        return i, i / SR - start
    for start in whistles:
        for b in (0, 0.35, 0.70):
            i, u = cut(start + b, 0.2)
            env = np.minimum(1, u / 0.004) * np.minimum(1, (0.2 - u) / 0.01)
            wobble = np.sin(2 * np.pi * 35 * u)
            s[i] += gain * env * (1 + 0.4 * wobble) * np.sin(2 * np.pi * 3000 * u + 3 * wobble)
    for start in blasts:
        i, u = cut(start, 0.8)
        s[i] += gain * np.sin(2 * np.pi * 3200 * u)
    for start in claps:
        i, _ = cut(start, 0.005)
        s[i] += rng.uniform(-gain, gain, i.size)
    return s.astype(np.float32)


def frames(fps, duration, crossings=(), claps=(), flicker=0.0):
    empty = np.full((H, W), 90, np.uint8)
    empty[::20] = 70
    for i in range(round(duration * fps)):
        t = i / fps
        img = empty.copy()
        for c in crossings:
            x = runner_x(t, c)
            a, b = max(0, round(x - 30)), min(W, round(x + 30))
            if a < b:
                img[80:280, a:b] = 220
        if claps:
            gap = min(100.0, 800 * min(abs(t - c) for c in claps))
            img[130:230, max(0, round(320 - gap / 2 - 60)):round(320 - gap / 2)] = 220
            img[130:230, round(320 + gap / 2):round(320 + gap / 2 + 60)] = 220
        if flicker:
            img = np.clip(img * (1 + flicker * np.sin(2 * np.pi * 20 * t)), 0, 255).astype(np.uint8)
        yield img.tobytes()


def make_video(path, fps, duration, crossings=(), whistles=(), k=0.0, audio_start=0.0,
               noise=0.01, gain=0.5, claps=(), flicker=0.0, audio=True, seed=1):
    """crossings, whistles e claps in secondi del video; l'audio è spostato di k."""
    path = Path(path)
    sound = path.with_suffix(".f32")
    out = path if not audio_start else path.with_name("_" + path.name)
    travel = 1 / speed_of_sound(10)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-"]
    if audio:
        whistle_audio(duration, [w + k for w in whistles], noise, gain,
                      claps=[c + travel + k for c in claps], seed=seed).tofile(sound)
        cmd += ["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(sound), "-c:a", "aac", "-b:a", "128k"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-bf", "2", "-g", "60", "-pix_fmt", "yuv420p", str(out)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in frames(fps, duration, crossings, claps, flicker):
        p.stdin.write(f)
    p.stdin.close()
    assert p.wait() == 0
    sound.unlink(missing_ok=True)
    if audio_start:
        ffmpeg("-i", out, "-itsoffset", audio_start, "-i", out, "-map", "0:v", "-map", "1:a", "-c", "copy", path)
        out.unlink()


def make_numbered(path, count, fps, *codec):
    """Ogni fotogramma porta scritto il suo numero, in 12 barre chiare o scure."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
                          "-r", str(fps), "-i", "-", *codec, str(path)], stdin=subprocess.PIPE)
    for i in range(count):
        img = np.full((H, W), 90, np.uint8)
        for b in range(12):
            img[100:260, 20 + b * 50:60 + b * 50] = 220 if i >> b & 1 else 20
        p.stdin.write(img.tobytes())
    p.stdin.close()
    assert p.wait() == 0


def read_number(gray) -> int:
    return sum(1 << b for b in range(12) if gray[180, 30 + b * 50:50 + b * 50].mean() > 120)


def read_gray(path) -> np.ndarray:
    raw = ffmpeg("-i", path, "-frames:v", "1", "-f", "image2pipe", "-c:v", "pgm", "-pix_fmt", "gray", "-")
    _, size, _, pixels = raw.split(b"\n", 3)
    w, h = map(int, size.split())
    return np.frombuffer(pixels, np.uint8).reshape(h, w)
