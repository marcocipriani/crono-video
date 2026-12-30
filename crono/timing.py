"""Calcoli dei tempi. Istanti in secondi, distanze in metri, punti in pixel."""
from statistics import median

Point = tuple[float, float]
Line = tuple[Point, Point]  # cono vicino, cono lontano


def speed_of_sound(temp_c: float) -> float:
    return 331.3 + 0.606 * temp_c


def line_distance(p: Point, line: Line) -> float:
    """Pixel in orizzontale tra il punto e la linea, alla stessa altezza."""
    (x1, y1), (x2, y2) = line
    if y1 == y2:
        raise ValueError("I due punti della linea devono avere altezze diverse")
    return p[0] - (x1 + (x2 - x1) * (p[1] - y1) / (y2 - y1))


def crossing_time(t1: float, p1: Point, t2: float, p2: Point, line: Line) -> float:
    d1, d2 = line_distance(p1, line), line_distance(p2, line)
    if d1 * d2 > 0 or d1 == d2:
        raise ValueError("I due clic devono stare ai lati opposti della linea")
    return t1 + (t2 - t1) * d1 / (d1 - d2)


def common_time(x: float, whistle: float, k: float, dist_m: float, temp_c: float) -> float:
    """Istante del video espresso in secondi dal fischio, uguale per tutti i telefoni."""
    return x - (whistle - k) + dist_m / speed_of_sound(temp_c)


def local_time(common: float, whistle: float, k: float, dist_m: float, temp_c: float) -> float:
    return common + (whistle - k) - dist_m / speed_of_sound(temp_c)


def av_offset(contacts: list[float], onsets: list[float], dist_m: float, temp_c: float) -> float:
    """Ritardo dell'audio rispetto alle immagini. Positivo se il suono arriva dopo."""
    return median(o - c for c, o in zip(contacts, onsets, strict=True)) - dist_m / speed_of_sound(temp_c)
