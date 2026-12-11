import csv
from bisect import bisect_right
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Trace:
    times: tuple[float, ...]
    rates: tuple[float, ...]

    def rate_at(self, time):
        """Return the sample active at *time*.

        A trace row applies from its timestamp onward, so a download starting
        exactly at a rate change must use the new sample, not the previous one.
        """
        return self.rates[max(0, bisect_right(self.times, time) - 1)]

    def finish(self, start, kilobits):
        now = start
        left = kilobits
        while left > 1e-9:
            position = bisect_right(self.times, now)
            rate = self.rate_at(now)
            if position == len(self.times):
                return now + left / rate
            edge = self.times[position]
            capacity = rate * (edge - now)
            if left <= capacity:
                return now + left / rate
            left -= capacity
            now = edge
        return now


def read_trace(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames is None:
            return None
        if not {"time_s", "kbps"}.issubset(reader.fieldnames):
            raise ValueError("Trace needs time_s and kbps columns.")
        times, rates = [], []
        for row in reader:
            try:
                time, rate = float(row["time_s"]), float(row["kbps"])
            except (TypeError, ValueError) as error:
                raise ValueError(f"Trace line {reader.line_num} needs numeric values.") from error
            if not isfinite(time) or not isfinite(rate) or rate <= 0:
                raise ValueError(f"Trace line {reader.line_num} needs finite values and positive kbps.")
            if (not times and time != 0) or (times and time <= times[-1]):
                raise ValueError("Trace times must start at zero and strictly increase.")
            times.append(time)
            rates.append(rate)
    return Trace(tuple(times), tuple(rates)) if times else None
