import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import sys

from clips import LEVELS, SECONDS, read_clips
from policy import State, baseline, choose_level
from score import compare, write_steps
from trace import read_trace

DATA = Path(__file__).resolve().parent / "data"
START_BUFFER = 8


@dataclass(frozen=True)
class Step:
    index: int
    level: int
    quality: float
    kilobits: int
    started_at: float
    finished_at: float
    buffer_s: float
    stall_s: float


@dataclass(frozen=True)
class Play:
    steps: list[Step]
    startup: float
    playback_start: float
    ended_at: float


def replay(clip, trace, policy):
    now = buffer = startup = playback_start = 0.0
    playing = False
    steps, recent, download_times, chosen_levels = [], [], [], []
    target = min(START_BUFFER, len(clip.segments) * SECONDS)
    for index, segment in enumerate(clip.segments):
        state = State(index, segment.complexity, segment.quality, buffer,
                      tuple(recent[-5:]), steps[-1].level if steps else None,
                      tuple(download_times[-5:]), tuple(chosen_levels[-5:]))
        level = policy(state)
        if type(level) is not int or not 0 <= level < len(LEVELS):
            raise ValueError("Policy must return a valid level index.")
        size = LEVELS[level] * SECONDS
        arrival = trace.finish(now, size)
        elapsed = arrival - now
        recent.append(size / elapsed)
        download_times.append(elapsed)
        chosen_levels.append(level)
        stall = 0.0
        if playing:
            spent = elapsed
            stall = max(0.0, spent - buffer)
            buffer = max(0.0, buffer - spent)
        buffer += SECONDS
        if not steps:
            startup = arrival
        if not playing and buffer >= target:
            playing = True
            playback_start = arrival
        steps.append(Step(index, level, segment.quality[level], size,
                          now, arrival, buffer, stall))
        now = arrival
    return Play(steps, startup, playback_start, now + buffer)


def arguments():
    parser = argparse.ArgumentParser(description="Replay a clip against a bandwidth trace.")
    parser.add_argument("--clip", default="football", help="clip name or all; defaults to football")
    parser.add_argument("--clips", type=Path, default=DATA / "clips.json")
    parser.add_argument("--trace", type=Path, default=DATA / "traces" / "mobile.csv")
    parser.add_argument("--steps", type=Path, help="write the two playback runs to a CSV")
    return parser.parse_args()


def main():
    args = arguments()
    try:
        clips = read_clips(args.clips)
        trace = read_trace(args.trace)
        if not clips or trace is None:
            print("No segments or trace samples to simulate.")
            return 0
        if args.clip != "all" and args.clip not in clips:
            raise ValueError("Unknown clip; choose " + ", ".join(clips))
        selected = clips.values() if args.clip == "all" else (clips[args.clip],)
        runs = []
        for clip in selected:
            if not clip.segments:
                print(f"{clip.name}: no segments to simulate.")
                continue
            first = replay(clip, trace, baseline)
            second = replay(clip, trace, choose_level)
            print(compare(clip.name, args.trace.name, first, second))
            runs.append((clip.name, first, second))
        if args.steps:
            if args.steps.resolve() in (args.trace.resolve(), args.clips.resolve()):
                raise ValueError("Choose an output path different from the inputs.")
            write_steps(args.steps, runs)
    except (OSError, ValueError, csv.Error) as error:
        print(f"Could not run the simulation: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
