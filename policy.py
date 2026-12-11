from dataclasses import dataclass
from statistics import mean

from clips import LEVELS, SECONDS


@dataclass(frozen=True)
class State:
    segment_index: int
    complexity: float
    quality: tuple[float, ...]
    buffer_s: float
    recent_kbps: tuple[float, ...]
    previous_level: int | None
    recent_download_s: tuple[float, ...] = ()
    recent_levels: tuple[int, ...] = ()


def baseline(state):
    if not state.recent_kbps:
        return 0
    estimates = state.recent_kbps[-3:]
    budget = .75 * sum(estimates) / len(estimates)
    feasible = [index for index, bitrate in enumerate(LEVELS) if bitrate <= budget]
    return feasible[-1] if feasible else 0


# Adaptive policy defaults. Keep these separate from the baseline for fair comparison.
THROUGHPUT_WINDOW = 5
SAFETY_MARGIN = .85
LOW_BUFFER_S = 4.0
BUFFER_RESERVE_S = .5
UPSWITCH_BUFFER_S = 6.0
UPSWITCH_STABLE_SEGMENTS = 3
UPSWITCH_COOLDOWN_SEGMENTS = 2
STABILITY_CV_LIMIT = .20
BUFFER_USAGE_LIMIT_FRACTION = .70
SWITCH_PENALTY = 1.5
PER_LEVEL_PENALTY = .7
MIN_QUALITY_GAIN = SWITCH_PENALTY


def _conservative_goodput(samples):
    """Blend a recent average with the lower quartile to resist sudden drops."""
    recent = tuple(max(0.0, value) for value in samples[-THROUGHPUT_WINDOW:] if value > 0)
    if not recent:
        return 0.0
    ordered = sorted(recent)
    lower_quartile = ordered[int((len(ordered) - 1) * .25)]
    return min(mean(recent), lower_quartile * 1.15)


def _network_stable(samples, download_times):
    recent = tuple(samples[-UPSWITCH_STABLE_SEGMENTS:])
    recent_times = tuple(download_times[-UPSWITCH_STABLE_SEGMENTS:])
    if len(recent_times) < UPSWITCH_STABLE_SEGMENTS:
        return False
    if len(recent) < UPSWITCH_STABLE_SEGMENTS:
        return False
    average = mean(recent)
    if average <= 0:
        return False
    variance = mean((value - average) ** 2 for value in recent)
    rate_cv = variance ** .5 / average
    time_average = mean(recent_times)
    if time_average <= 0:
        return False
    time_variance = mean((value - time_average) ** 2 for value in recent_times)
    time_cv = time_variance ** .5 / time_average
    return rate_cv <= STABILITY_CV_LIMIT and time_cv <= STABILITY_CV_LIMIT


def choose_level(state):
    """Choose a level using buffer safety, conservative goodput, and hysteresis."""
    goodput = _conservative_goodput(state.recent_kbps)
    if goodput <= 0:
        return 0

    # A depleted buffer needs an immediate, conservative response.
    if state.buffer_s <= LOW_BUFFER_S:
        return 0

    safe_download_s = max(0.0, state.buffer_s - BUFFER_RESERVE_S)
    candidates = []
    for index, bitrate in enumerate(LEVELS):
        download_s = bitrate * SECONDS / (goodput * SAFETY_MARGIN)
        # Leave headroom for estimator error; the predicted fetch must use at most
        # 70% of buffered media, while respecting the absolute reserve above.
        if download_s <= min(safe_download_s, state.buffer_s * BUFFER_USAGE_LIMIT_FRACTION):
            candidates.append(index)
    if not candidates:
        return 0

    current = state.previous_level
    if current is None or not 0 <= current < len(LEVELS):
        return candidates[-1]

    # The objective combines the segment's proxy quality with a switching cost.
    def utility(index):
        switch_cost = (SWITCH_PENALTY + PER_LEVEL_PENALTY * abs(index - current)
                       if index != current else 0.0)
        return state.quality[index] - switch_cost

    target = max(candidates, key=utility)
    if target == current:
        return current

    # Downswitch right away if the current rendition no longer fits the safety
    # envelope. Otherwise require a material quality gain and observe cooldown.
    current_safe = current in candidates
    if target < current and not current_safe:
        return target
    if utility(target) - utility(current) < MIN_QUALITY_GAIN:
        return current

    if target > current:
        history = state.recent_levels
        same_as_current = 0
        for level in reversed(history):
            if level != current:
                break
            same_as_current += 1
        cooled_down = same_as_current >= UPSWITCH_COOLDOWN_SEGMENTS
        if (not cooled_down or state.buffer_s < UPSWITCH_BUFFER_S
                or not _network_stable(state.recent_kbps, state.recent_download_s)):
            return current
        # Recover one rung at a time after stable conditions return.
        return min(target, current + 1)

    return target


# Public, serializable policy configuration included in replay experiment reports.
POLICY_PARAMETERS = {
    "throughput_window": THROUGHPUT_WINDOW,
    "safety_margin": SAFETY_MARGIN,
    "low_buffer_s": LOW_BUFFER_S,
    "buffer_reserve_s": BUFFER_RESERVE_S,
    "upswitch_buffer_s": UPSWITCH_BUFFER_S,
    "upswitch_stable_segments": UPSWITCH_STABLE_SEGMENTS,
    "upswitch_cooldown_segments": UPSWITCH_COOLDOWN_SEGMENTS,
    "stability_cv_limit": STABILITY_CV_LIMIT,
    "buffer_usage_limit_fraction": BUFFER_USAGE_LIMIT_FRACTION,
    "switch_penalty": SWITCH_PENALTY,
    "minimum_quality_gain": MIN_QUALITY_GAIN,
    "per_level_penalty": PER_LEVEL_PENALTY,
}
