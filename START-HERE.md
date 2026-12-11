# Start here

Install Python 3.10 or newer. No third-party Python packages are required. From
this folder start the web desk:

```sh
python desk.py
```

Open <http://127.0.0.1:8000/>. Choose a segment profile and either a Network
Scenario or a normal/custom trace. The six fixed scenarios and their descriptions
are supplied by the backend. Press **Run replay** to compare baseline and
adaptive policies on the same data. Use the timeline slider to inspect bandwidth,
buffer, bitrate, and shock timestamps. Download the matching backend experiment
record with **Download Experiment JSON**.

To add a custom CSV trace to the menu, run:

```sh
python desk.py --trace path/to/trace.csv
```

The CSV needs `time_s,kbps` columns. For the CLI simulator and step CSV export,
run `python sim.py --clip all --trace data/traces/home.csv --steps replay.csv`.
Run the full test suite with `python -m unittest discover -s tests -v`.

The top of the page retains the guided football lesson and local video workflow.
The quality figures in the simulator are precomputed proxy scores, not VMAF.
