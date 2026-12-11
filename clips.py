import json
from dataclasses import dataclass
from math import isfinite

LEVELS = (300, 750, 1500, 3000, 6000)
SECONDS = 4


@dataclass(frozen=True)
class Segment:
    complexity: float
    quality: tuple[float, ...]


@dataclass(frozen=True)
class Clip:
    name: str
    segments: tuple[Segment, ...]


def number(value, lo, hi, name):
    if type(value) not in (int, float) or not isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi}.")
    return float(value)


def segment_of(item):
    if not isinstance(item, dict) or not isinstance(item.get("quality"), list):
        raise ValueError("Each segment needs complexity and a quality list.")
    complexity = number(item.get("complexity"), 0, 1, "complexity")
    quality = tuple(number(value, 0, 100, "quality") for value in item["quality"])
    if len(quality) != len(LEVELS) or tuple(sorted(quality)) != quality:
        raise ValueError("Quality needs five values in bitrate order.")
    return Segment(complexity, quality)


def read_clips(path):
    text = path.read_text(encoding="utf-8-sig")
    raw = json.loads(text) if text.strip() else {}
    if not isinstance(raw, dict):
        raise ValueError("Clip file needs named clips.")
    clips = {}
    for name, rows in raw.items():
        if not name.strip() or not isinstance(rows, list):
            raise ValueError("Every clip needs a name and a segment list.")
        clips[name] = Clip(name, tuple(segment_of(row) for row in rows))
    return clips
