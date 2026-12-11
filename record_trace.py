"""Sample download throughput from an HTTP file on a network you use."""
import argparse
import csv
from pathlib import Path
from time import perf_counter
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def record(url, seconds):
    request = Request(url, headers={"Cache-Control": "no-cache"})
    samples = []
    with urlopen(request, timeout=5) as connection:
        started = window = perf_counter()
        count = 0
        while True:
            block = connection.read1(65536)
            count += len(block)
            now = perf_counter()
            elapsed = now - window
            if elapsed >= 1 or (count and not block):
                rate = max(1, round(0.008 * count / max(elapsed, 0.000001)))
                samples.append((round(window - started, 3), rate))
                window, count = now, 0
            if not block or now - started >= seconds:
                break
    if not samples:
        raise ValueError("The server sent no data.")
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="HTTP(S) address of a large test file you have permission to download")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=15, choices=range(1, 61), metavar="1-60")
    args = parser.parse_args()
    if urlsplit(args.url).scheme not in {"http", "https"}:
        parser.error("Use an HTTP or HTTPS address.")
    try:
        samples = record(args.url, args.seconds)
        with args.output.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("time_s", "kbps"))
            writer.writerows(samples)
    except (OSError, URLError, ValueError) as error:
        parser.exit(1, f"Could not record trace: {error}\n")
    print(f"Saved {len(samples)} samples to {args.output}.")


if __name__ == "__main__":
    main()
