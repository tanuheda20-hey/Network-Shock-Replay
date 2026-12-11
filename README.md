# Network Shock Replay
 A deterministic network simulation platform for replaying bandwidth disruptions, detecting network shocks and comparing baseline versus buffer-aware adaptive streaming policies.

Network Shock Replay compares a throughput baseline with a buffer-aware adaptive
policy using the same segment profile and the same deterministic network trace.
It is a Python simulation with proxy picture-quality values; it does not stream
real media or calculate VMAF.

## Install and start

Install Python 3.10 or later. The project uses only the Python standard library,
so no `pip install` step is required. From the project folder run:

```sh
python desk.py
```
https://github.com/tanuheda20-hey/Network-Shock-Replay.git
Open <http://127.0.0.1:8000/>. Stop the server with Ctrl+C. To use another port,
run `python desk.py --port 8080` and open that local address.

## Choose and run a replay

Choose a segment profile, then either choose one of the six fixed **Network
Scenario** options or leave the scenario set to **Normal trace** and select a
normal or custom trace. The predefined scenarios are Stable Wi-Fi, Metro tunnel
signal loss, Sudden bandwidth collapse, Public Wi-Fi congestion, Mobile hotspot
fluctuation, and Gradual network recovery. Their CSVs are fixed and replay
repeatably. The selected scenario description appears below the controls.

Select **Run replay**. The backend loads the exact scenario CSV named in its
scenario registry. If a scenario or trace is unknown or unreadable, the replay
shows an error rather than substituting another trace. With no scenario selected,
the normal trace menu remains in effect. Pass a custom CSV at server startup to
add it to that menu:

```sh
python desk.py --trace path/to/your_trace.csv
```

The custom CSV must have `time_s,kbps` columns. Times must start at zero and
increase strictly; rates must be positive. `record_trace.py` can create a measured
trace from a reachable test file, for example:

```sh
python record_trace.py http://DEVICE_IP:8000/sample.bin wifi.csv
python desk.py --trace wifi.csv
```

## Compare policies and inspect shocks

The table reports average proxy quality, transferred decimal MB, quality per MB,
rebuffer ratio, total rebuffer time, startup time, and bitrate changes. Both runs
use the same clip and trace. The event summary and chart are generated from actual
simulation output. The chart aligns bandwidth, buffer at segment arrival, and
selected bitrate. It marks detected bandwidth drops, signal-loss events, and
recoveries at the matching CSV timestamps. Move the time slider to inspect the
network rate and both policy states at that moment.

The adaptive policy is a deterministic rule-based heuristic, not machine learning.
It uses recent throughput and segment download time, buffer occupancy, a safety
margin, quality-switching penalties, and cooldown/hysteresis. The baseline in
`policy.py` remains unchanged for comparison.

## Experiment JSON

Choose **Download Experiment JSON** after a replay. The downloaded file is the
backend-generated experiment payload and includes a deterministic experiment ID,
scenario and trace identity, trace SHA-256, clip SHA-256, simulation settings,
policy parameters, detected shock timestamps, both policy step sequences, metrics,
and calculated observations.

## Existing simulator and exports

Run the command-line comparison with:

```sh
python sim.py
python sim.py --clip all --trace data/traces/home.csv --steps replay.csv
```

The `--steps` option writes the existing CSV export for both policies. The guided
video lesson and its local-video option remain available at the top of the desk.

## Tests

Run all simulator, policy, web routing, scenario, shock, reproducibility, and
experiment payload tests with:

```sh
python -m unittest discover -s tests -v
```

See [START-HERE.md](START-HERE.md) for the short start guide.
