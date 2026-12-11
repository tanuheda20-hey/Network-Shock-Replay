import csv
from dataclasses import dataclass
from statistics import mean

from clips import LEVELS, SECONDS


@dataclass(frozen=True)
class Summary:
    quality: float
    transferred_mb: float
    quality_per_mb: float
    rebuffer_ratio: float
    startup_s: float


def summarize(play):
    if not play.steps:
        return Summary(0, 0, 0, 0, 0)
    quality = mean(step.quality for step in play.steps)
    transferred = sum(step.kilobits for step in play.steps) / 8000
    stall = sum(step.stall_s for step in play.steps)
    clip_seconds = len(play.steps) * SECONDS
    return Summary(quality, transferred, quality / transferred,
                   stall / (clip_seconds + stall), play.startup)


def compare(clip, trace, reference, candidate):
    fields = [
        ("Mean proxy quality", "quality", ".2f"),
        ("Transferred (MB)", "transferred_mb", ".2f"),
        ("Proxy quality per MB", "quality_per_mb", ".3f"),
        ("Rebuffer ratio", "rebuffer_ratio", ".2%"),
        ("Startup (s)", "startup_s", ".2f"),
    ]
    first, second = summarize(reference), summarize(candidate)
    lines = [f"{clip} | {trace} | {len(reference.steps)} segments",
             f"{'Metric':<24}{'Baseline':>12}{'Policy':>12}"]
    for label, field, formatting in fields:
        a = format(getattr(first, field), formatting)
        b = format(getattr(second, field), formatting)
        lines.append(f"{label:<24}{a:>12}{b:>12}")
    return "\n".join(lines)


def write_steps(path, runs):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("clip", "policy", "segment", "bitrate_kbps", "proxy_quality",
                         "start_s", "arrival_s", "buffer_s", "stall_s"))
        for clip, baseline, candidate in runs:
            for name, play in (("baseline", baseline), ("policy", candidate)):
                for step in play.steps:
                    writer.writerow((clip, name, step.index + 1, LEVELS[step.level], step.quality,
                                     round(step.started_at, 6), round(step.finished_at, 6),
                                     round(step.buffer_s, 6), round(step.stall_s, 6)))
