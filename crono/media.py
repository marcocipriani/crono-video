"""Tutte le chiamate a ffmpeg e ffprobe. I video originali si leggono soltanto.

Gli istanti sono in secondi dallo start_time del file, uguali per audio e immagini.
"""
import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .timing import Line

AUDIO_RATE = 16000
STRIP_H, STRIP_W, THUMB_H = 90, 24, 10


class MediaError(Exception):
    pass


@dataclass(frozen=True)
class Video:
    path: Path
    fps: float
    duration: float
    audio_duration: float  # 0 = senza audio
    times: np.ndarray
    keys: np.ndarray  # istanti dei fotogrammi completi, da cui si può iniziare a leggere


def _run(path: Path, *cmd) -> bytes:
    try:
        return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, stdin=subprocess.DEVNULL).stdout
    except FileNotFoundError:
        raise MediaError(f"{cmd[0]} non trovato: installalo con «brew install ffmpeg»") from None
    except subprocess.CalledProcessError as e:
        detail = e.stderr.decode(errors="replace").strip().splitlines()
        raise MediaError(f"{path.name}: video non leggibile ({detail[-1] if detail else 'errore sconosciuto'})") from None


def probe(path: Path) -> Video:
    path = Path(path)
    info = json.loads(_run(path, "ffprobe", "-v", "error", "-show_entries",
                           "stream=codec_type,duration:format=start_time,duration", "-of", "json", path))
    kinds = {s["codec_type"]: s for s in reversed(info.get("streams", []))}
    if "video" not in kinds:
        raise MediaError(f"{path.name}: non contiene immagini")
    start = float(info["format"].get("start_time", 0))
    packets = _run(path, "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                   "packet=pts_time,flags", "-of", "csv=p=0", path).decode().split()
    rows = [p.split(",") for p in packets]
    # D = pacchetto scartato dal montaggio del file: ffmpeg non lo mostra
    rows = sorted((float(r[0]) - start, r[1]) for r in rows if r[0] != "N/A" and "D" not in r[1])
    times = np.array([t for t, _ in rows])
    if times.size < 2:
        raise MediaError(f"{path.name}: troppi pochi fotogrammi")
    span = float(times[-1] - times[0])
    fps = (times.size - 1) / span
    audio = kinds.get("audio")
    audio_duration = float(audio.get("duration") or info["format"]["duration"]) if audio else 0.0
    return Video(path, fps, span + 1 / fps, audio_duration, times, np.array([t for t, flags in rows if "K" in flags]))


def read_audio(path: Path) -> np.ndarray:
    # first_pts=0 riempie di silenzio l'inizio se l'audio parte dopo il video:
    # senza, tutti gli istanti si spostano di decine di millesimi.
    raw = _run(Path(path), "ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0",
               "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", AUDIO_RATE, "-f", "f32le", "-")
    return np.frombuffer(raw, np.float32)


def _seek(v: Video, first: int, *before) -> tuple[list, str]:
    """Comando e filtro per leggere a partire dal fotogramma first."""
    if not 0 <= first < v.times.size:
        raise MediaError(f"{v.path.name}: il fotogramma {first} non esiste")
    start = 0.0
    wanted = (v.times[first - 1] + v.times[first]) / 2 if first else -1.0
    # In alcuni HEVC i fotogrammi attorno a una chiave si perdono se si inizia da lì:
    # si parte due chiavi prima e si sceglie in base all'istante, non contando.
    earlier = v.keys[v.keys < wanted]
    if earlier.size > 2:
        start = float(earlier[-3])
    cmd = ["ffmpeg", "-v", "error", "-y", *before, *(["-ss", f"{start:.6f}"] if start else []),
           "-i", v.path, "-map", "0:v:0", "-fps_mode", "passthrough"]
    return cmd, f"select=gte(t\\,{wanted - start:.6f})"


def extract_frames(v: Video, first: int, count: int, out_dir: Path) -> list[Path]:
    count = min(count, v.times.size - first)
    seek, pick = _seek(v, first)
    out = [Path(out_dir) / f"{i:06d}.jpg" for i in range(first, first + count)]
    if all(p.exists() for p in out):
        return out
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    # cartella temporanea: chi legge nel frattempo non trova immagini a metà
    with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
        _run(v.path, *seek, "-vf", pick, "-frames:v", count, "-q:v", "3", "-start_number", first, Path(tmp) / "%06d.jpg")
        for p in out:
            if not (Path(tmp) / p.name).exists():
                raise MediaError(f"{v.path.name}: il fotogramma {int(p.stem)} non si legge")
            os.replace(Path(tmp) / p.name, p)
    return out


def read_strip(v: Video, first: int, count: int, x_center: float) -> np.ndarray:
    """Striscia stretta attorno alla linea, in grigio, rimpicciolita e senza sfarfallio."""
    count = min(count, v.times.size - first)
    # Sotto la striscia si accoda l'intero fotogramma in miniatura: dà la luce
    # della scena senza che il corpo sulla linea la falsi.
    graph = (",split[a][b];"
             f"[a]crop=w=iw*0.08:h=ih*0.6:x='max(0,min(iw-ow,iw*{x_center:.5f}-ow/2))':y=ih*0.2,"
             f"scale={STRIP_W}:{STRIP_H}:flags=area,format=gray[s];"
             f"[b]scale={STRIP_W}:{THUMB_H}:flags=area,format=gray[t];[s][t]vstack")
    def read(*before):
        seek, pick = _seek(v, first, *before)
        return _run(v.path, *seek, "-vf", pick + graph, "-frames:v", count, "-f", "rawvideo", "-")
    try:
        raw = read("-hwaccel", "videotoolbox")
    except MediaError:
        raw = read()
    img = np.frombuffer(raw, np.uint8).reshape(-1, STRIP_H + THUMB_H, STRIP_W)
    light = np.maximum(img[:, STRIP_H:].mean(axis=(1, 2), dtype=np.float32), 1)
    gain = (np.median(light) / light)[:, None, None]
    return np.clip(img[:, :STRIP_H] * gain, 0, 255).astype(np.uint8)


def read_frame(v: Video, index: int) -> np.ndarray:
    seek, pick = _seek(v, index)
    raw = _run(v.path, *seek, "-vf", pick, "-frames:v", "1", "-f", "image2pipe", "-c:v", "ppm", "-pix_fmt", "rgb24", "-")
    _, size, _, pixels = raw.split(b"\n", 3)
    w, h = map(int, size.split())
    return np.frombuffer(pixels, np.uint8).reshape(h, w, 3)


def frame_size(v: Video) -> tuple[int, int]:
    """Larghezza e altezza come si vedono, dopo l'eventuale rotazione."""
    h, w, _ = read_frame(v, 0).shape
    return w, h


def save_photo(v: Video, index: int, line: Line, out: Path) -> None:
    img = read_frame(v, index).copy()
    h, w, _ = img.shape
    (x1, y1), (x2, y2) = line
    y = np.arange(h)
    x = np.round(x1 + (x2 - x1) * (y - y1) / (y2 - y1)).astype(int)
    for dx in range(-max(1, w // 960), max(1, w // 960) + 1):
        ok = (x + dx >= 0) & (x + dx < w)
        img[y[ok], x[ok] + dx] = (255, 0, 0)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                    "-i", "-", "-q:v", "3", str(out)], input=img.tobytes(), check=True, capture_output=True)
