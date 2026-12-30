"""Riconosce fischi, battiti di mani e passaggi sulla linea."""
import numpy as np

from .media import AUDIO_RATE

# Tre fischi corti
BLAST_MS = (60, 450)      # durata ammessa di un fischio
MAX_PAUSE_MS = 600        # pausa massima tra due fischi dello stesso gruppo
MIN_PEAK = 6.0            # quante volte il fischio supera il rumore di fondo
MIN_CORRELATION = 0.6     # sotto, il fischio non è riconosciuto con certezza

# Passaggio sulla linea: da ritarare con i video veri
PIXEL_CHANGE = 0.20       # quanto deve cambiare un pixel, rispetto alla luce dello sfondo
BODY_SHARE = 0.25         # parte della striscia coperta dal corpo
MIN_FRAMES = 2


def envelope(audio: np.ndarray, low=2000, high=5000) -> np.ndarray:
    """Forza del suono tra low e high Hz, un valore al millesimo."""
    n = 1 << (audio.size - 1).bit_length() if audio.size > 1 else 2
    spectrum = np.fft.rfft(audio, n)
    freq = np.fft.rfftfreq(n, 1 / AUDIO_RATE)
    spectrum[(freq < low) | (freq > high)] = 0
    power = np.fft.irfft(spectrum, n)[:audio.size] ** 2
    kernel = np.hanning(int(0.006 * AUDIO_RATE))
    smooth = np.convolve(power, kernel / kernel.sum(), "same")
    return np.sqrt(np.maximum(smooth, 0))[::AUDIO_RATE // 1000]


def _above(env: np.ndarray, threshold: float) -> list[list[int]]:
    edges = np.diff(np.concatenate(([0], (env > threshold).astype(np.int8), [0])))
    return [[int(a), int(b)] for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1))]


def find_whistles(env: np.ndarray) -> list[float]:
    base, high = np.median(env), np.percentile(env, 99.9)
    if high <= MIN_PEAK * base or high == 0:
        return []
    blasts: list[list[int]] = []
    for start, end in _above(env, _whistle_level(env)):
        if blasts and start - blasts[-1][1] < 60:
            blasts[-1][1] = end
        else:
            blasts.append([start, end])
    blasts = [b for b in blasts if BLAST_MS[0] <= b[1] - b[0] <= BLAST_MS[1]]
    found, i = [], 0
    while i + 2 < len(blasts):
        a, b, c = blasts[i:i + 3]
        if b[0] - a[1] < MAX_PAUSE_MS and c[0] - b[1] < MAX_PAUSE_MS:
            found.append(a[0] / 1000)
            i += 3
        else:
            i += 1
    return found


def _whistle_level(env: np.ndarray) -> float:
    base = np.median(env)
    return base + 0.25 * (np.percentile(env, 99.9) - base)


def _lag(ref: np.ndarray, other: np.ndarray) -> int:
    """Ritardo in millesimi tra le due registrazioni."""
    # Tagliare i picchi dà a ogni fischio lo stesso peso, forte o debole.
    ref, other = np.minimum(ref, _whistle_level(ref)), np.minimum(other, _whistle_level(other))
    n = 1 << (ref.size + other.size).bit_length()
    c = np.fft.irfft(np.fft.rfft(other - other.mean(), n) * np.conj(np.fft.rfft(ref - ref.mean(), n)), n)
    # Se un telefono ha pochi fischi, più abbinamenti sono possibili:
    # vale quello con i telefoni avviati quasi insieme.
    good = np.flatnonzero(c >= 0.85 * c.max())
    good = np.where(good > n // 2, good - n, good)
    near = int(good[np.abs(good).argmin()])
    return near - 150 + int(c[np.arange(near - 150, near + 151) % n].argmax())


def align(ref: np.ndarray, other: np.ndarray, whistles: list[float]) -> list[float | None]:
    """Istante di ogni fischio nell'altro telefono. None se non si riconosce."""
    lag, result = _lag(ref, other), []
    for w in whistles:
        start = max(0, round(w * 1000) - 100)
        template = ref[start:start + 1300]
        first = max(0, start + lag - 150)
        window = other[first:max(0, start + lag + 150 + template.size)]
        if window.size < template.size:
            result.append(None)
            continue
        tpl = template - template.mean()
        views = np.lib.stride_tricks.sliding_window_view(window, tpl.size)
        views = views - views.mean(axis=1, keepdims=True)
        norm = np.linalg.norm(views, axis=1) * np.linalg.norm(tpl)
        score = np.divide(views @ tpl, norm, out=np.zeros(norm.size), where=norm > 0)
        i = int(score.argmax())
        if score[i] < MIN_CORRELATION:
            result.append(None)
            continue
        shift = 0.0
        if 0 < i < score.size - 1:
            a, b, c = score[i - 1:i + 2]
            shift = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0.0
        result.append(w + (first + i + shift - start) / 1000)
    return result


def find_claps(audio: np.ndarray) -> list[float]:
    env = envelope(audio, 1000, 7000)
    if env.max() <= MIN_PEAK * np.median(env):
        return []
    claps: list[int] = []
    for start, _ in _above(env, 0.3 * env.max()):
        if not claps or start - claps[-1] >= 400:
            claps.append(start)
    return [c / 1000 for c in claps]


def find_crossing(strip: np.ndarray) -> int | None:
    """Fotogramma in cui il corpo copre di più la linea, al primo passaggio."""
    if len(strip) < MIN_FRAMES:
        return None
    background = np.median(strip[::max(1, len(strip) // 200)], axis=0)
    change = np.abs(strip - background) > PIXEL_CHANGE * max(background.mean(), 1)
    share = change.mean(axis=(1, 2))
    for start, end in _above(share, BODY_SHARE):
        if end - start >= MIN_FRAMES:
            return start + int(share[start:end].argmax())
    return None
