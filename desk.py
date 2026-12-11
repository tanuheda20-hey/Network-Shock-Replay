import os
import argparse
import csv
import hashlib
import json
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from clips import SECONDS
from policy import POLICY_PARAMETERS
from score import summarize
from sim import DATA, LEVELS, START_BUFFER, baseline, choose_level, read_clips, read_trace, replay

SCENARIOS = {
    "stable-wifi": {"name": "Stable Wi-Fi", "description": "Steady 8 Mbps Wi-Fi with small repeatable variation.", "file": "stable_wifi.csv"},
    "metro-tunnel": {"name": "Metro tunnel signal loss", "description": "A tunnel causes a radio blackout, followed by signal reacquisition.", "file": "metro_tunnel.csv"},
    "bandwidth-collapse": {"name": "Sudden bandwidth collapse", "description": "A sharp capacity drop holds low before recovery.", "file": "bandwidth_collapse.csv"},
    "public-wifi": {"name": "Public Wi-Fi congestion", "description": "Repeatable congestion pulses as other clients join and leave.", "file": "public_wifi_congestion.csv"},
    "mobile-hotspot": {"name": "Mobile hotspot fluctuation", "description": "Deterministic cellular swings across strong and weak coverage.", "file": "mobile_hotspot.csv"},
    "gradual-recovery": {"name": "Gradual network recovery", "description": "A sustained low rate rises in fixed steps as service recovers.", "file": "gradual_recovery.csv"},
}
SCENARIO_TRACES = DATA / "traces"
UI = Path(__file__).resolve().parent / "web"
ASSETS = {
    "/": ("index.html", "text/html"), "/desk.css": ("desk.css", "text/css"),
    "/replay.js": ("replay.js", "text/javascript"), "/player.js": ("player.js", "text/javascript"),
    "/media/training-ground.mp4": ("media/training-ground.mp4", "video/mp4"),
    "/media/training-ground-low.mp4": ("media/training-ground-low.mp4", "video/mp4"),
}
TRACES = {name: DATA / "traces" / f"{name}.csv" for name in ("mobile", "home", "evening")}


def shock_events(trace):
    """Derive noteworthy rate changes from actual trace rows and timestamps."""
    events = []
    for (previous_time, previous), (time, rate) in zip(
            zip(trace.times, trace.rates), zip(trace.times[1:], trace.rates[1:])):
        ratio = rate / previous
        if ratio <= .65:
            kind = "signal_loss" if rate <= 300 and previous >= rate * 3 else "bandwidth_drop"
        elif ratio >= 1.25:
            kind = "recovery"
        else:
            continue
        label = {
            "signal_loss": "Signal loss",
            "bandwidth_drop": "Bandwidth drop",
            "recovery": "Recovery",
        }[kind]
        events.append({"time_s": time, "type": kind, "from_kbps": previous,
                       "to_kbps": rate, "label": label})
    return events


def play_data(clip, trace, policy):
    play = replay(clip, trace, policy)
    summary = asdict(summarize(play))
    # Startup is when the configured prebuffer target is met, not the first chunk arrival.
    summary["startup_s"] = play.playback_start
    summary["rebuffering_s"] = sum(step.stall_s for step in play.steps)
    summary["bitrate_changes"] = sum(
        left.level != right.level for left, right in zip(play.steps, play.steps[1:]))
    summary["minimum_buffer_s"] = min((step.buffer_s for step in play.steps), default=0.0)
    return {"summary": summary, "steps": [asdict(step) for step in play.steps],
            "playback_start": play.playback_start, "ended_at": play.ended_at}


def _clip_hash(clip):
    payload = json.dumps(asdict(clip), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def _insights(baseline_run, candidate_run, events):
    a, b = baseline_run["summary"], candidate_run["summary"]
    notes = []
    if events:
        notes.append("Network events: " + "; ".join(
            f"{event['label']} at {event['time_s']:g}s ({event['from_kbps']:g} to {event['to_kbps']:g} kbps)"
            for event in events))
    else:
        notes.append("No major bandwidth shock was detected in this trace.")
    if a["quality"] != b["quality"]:
        lower = "Baseline" if a["quality"] < b["quality"] else "Adaptive"
        notes.append(f"{lower} had the lower average proxy quality ({min(a['quality'], b['quality']):.2f} vs {max(a['quality'], b['quality']):.2f}).")
    else:
        notes.append(f"Average proxy quality matched at {a['quality']:.2f}.")
    for name, result in (("Baseline", baseline_run), ("Adaptive", candidate_run)):
        summary = result["summary"]
        steps = result["steps"]
        stalled = [step for step in steps if step["stall_s"] > 0]
        low = next((step for step in steps if step["buffer_s"] <= 2.0), None)
        if stalled:
            depleted_at = stalled[0]["finished_at"] - stalled[0]["stall_s"]
            notes.append(f"{name} buffer depleted at {depleted_at:.1f}s; this was its first dangerous low-buffer point.")
        elif low:
            notes.append(f"{name} first arrived with 2s or less buffered at {low['finished_at']:.1f}s.")
        else:
            notes.append(f"{name} buffer stayed above 2s at segment arrivals and did not deplete.")
        if stalled:
            notes.append(f"{name} had {len(stalled)} stalled segment arrivals, totaling {summary['rebuffering_s']:.2f}s; last stall ended at {stalled[-1]['finished_at']:.1f}s.")
            recovered = next((step for step in steps if step["index"] > stalled[-1]["index"] and step["stall_s"] == 0), None)
            if recovered:
                notes.append(f"{name} next completed a segment without rebuffering at {recovered['finished_at']:.1f}s.")
            else:
                notes.append(f"{name} did not complete another uninterrupted segment before replay ended.")
        else:
            notes.append(f"{name} had no rebuffering and remained uninterrupted for the replay.")
        notes.append(f"{name} transferred {summary['transferred_mb']:.2f} MB and changed bitrate {summary['bitrate_changes']} times.")
    more_data = "Baseline" if a["transferred_mb"] > b["transferred_mb"] else "Adaptive"
    if a["transferred_mb"] == b["transferred_mb"]:
        notes.append("Both policies used the same amount of data.")
    else:
        notes.append(f"{more_data} used more data.")
    more_stalls = "Baseline" if a["rebuffering_s"] > b["rebuffering_s"] else "Adaptive"
    if a["rebuffering_s"] == b["rebuffering_s"]:
        notes.append("Both policies had the same total rebuffering time.")
    else:
        notes.append(f"{more_stalls} had more total rebuffering time.")
    return notes


def build_experiment(clip, trace, source_type, source_id, source_name, path):
    baseline_run = play_data(clip, trace, baseline)
    candidate_run = play_data(clip, trace, choose_level)
    samples = list(zip(trace.times, trace.rates))
    events = shock_events(trace)
    experiment = {
        "schema": "synapse-network-shock-replay/v1",
        "clip": {"name": clip.name, "sha256": _clip_hash(clip), "segments": len(clip.segments)},
        "source": {"type": source_type, "id": source_id, "name": source_name,
                   "file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
        "simulation": {
            "segment_duration_s": SECONDS,
            "initial_buffer_target_s": min(START_BUFFER, len(clip.segments) * SECONDS),
            "initial_buffer_cap_s": START_BUFFER,
            "available_bitrates_kbps": list(LEVELS),
            "trace_sample_semantics": "Each sample applies from time_s onward until the next sample; the final rate carries through playback.",
            "policy_comparison_uses_identical_trace": True,
        },
        "policy_parameters": {"baseline": "policy.baseline", "adaptive": "policy.choose_level",
                              "adaptive_configuration": POLICY_PARAMETERS},
        "trace_samples_time_s_kbps": samples,
        "shock_events": events,
        "results": {"baseline": baseline_run, "adaptive": candidate_run},
        "insights": _insights(baseline_run, candidate_run, events),
    }
    experiment_id = hashlib.sha256(json.dumps(experiment, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
    experiment["experiment_id"] = experiment_id
    return experiment


class Desk(BaseHTTPRequestHandler):
    def send(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime if mime == "video/mp4" else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data, status=200):
        self.send(json.dumps(data, allow_nan=False).encode(), "application/json", status)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in ASSETS:
            self.send((UI / ASSETS[url.path][0]).read_bytes(), ASSETS[url.path][1])
        elif url.path == "/replay":
            self.replay_request(parse_qs(url.query))
        else:
            self.send_error(404)

    def replay_request(self, query):
        try:
            clips = read_clips(DATA / "clips.json")
            if "clip" not in query and "source" not in query:
                self.send_json({
                    "clips": list(clips), "traces": list(self.server.traces),
                    "scenarios": [{"id": key, "name": value["name"],
                                   "description": value["description"]}
                                  for key, value in SCENARIOS.items()],
                })
                return
            clip_id = query.get("clip", [""])[0]
            clip = clips.get(clip_id)
            source = query.get("source", [""])[0]
            scenario_id = None
            if source.startswith("scenario:"):
                scenario_id = source.partition(":")[2]
                scenario = SCENARIOS.get(scenario_id)
                if scenario is None:
                    self.send_json({"error": f"Unknown network scenario: {scenario_id}"}, 400)
                    return
                path = SCENARIO_TRACES / scenario["file"]
                source_type, source_id, source_name = "scenario", scenario_id, scenario["name"]
            elif source.startswith("trace:"):
                trace_id = source.partition(":")[2]
                path = self.server.traces.get(trace_id)
                if path is None:
                    self.send_json({"error": f"Unknown network trace: {trace_id}"}, 400)
                    return
                source_type, source_id, source_name = "trace", trace_id, trace_id
            elif source:
                self.send_json({"error": "Invalid replay source. Use scenario:<id> or trace:<id>."}, 400)
                return
            else:
                trace_id = query.get("trace", ["mobile"])[0]
                path = self.server.traces.get(trace_id)
                if path is None:
                    self.send_json({"error": f"Unknown network trace: {trace_id}"}, 400)
                    return
                source_type, source_id, source_name = "trace", trace_id, trace_id
            if clip is None:
                self.send_json({"error": f"Unknown segment profile: {clip_id}"}, 400)
                return
            trace = read_trace(path)
            if not clip.segments or trace is None:
                self.send_json({"error": "This replay has no segments or network samples."}, 400)
                return
            experiment = build_experiment(clip, trace, source_type, source_id, source_name, path)
            self.send_json({
                "levels": LEVELS, "network": experiment["trace_samples_time_s_kbps"],
                "shocks": experiment["shock_events"], "source_name": source_name,
                "scenario_id": scenario_id, "scenario_name": source_name if scenario_id else None,
                "scenario_description": SCENARIOS[scenario_id]["description"] if scenario_id else None,
                "experiment": experiment,
                "baseline": experiment["results"]["baseline"],
                "candidate": experiment["results"]["adaptive"],
            })
        except (OSError, ValueError, csv.Error) as error:
            self.send_json({"error": str(error)}, 400)


def main():
    parser = argparse.ArgumentParser(description="Start the streaming replay desk.")
   parser.add_argument(
    "--port",
    type=int,
    default=int(os.environ.get("PORT", 8000))
)
    parser.add_argument("--trace", type=Path, help="Add a custom network trace to the menu.")
    args = parser.parse_args()
   with ThreadingHTTPServer(("0.0.0.0", args.port), Desk) as server:
        server.traces = dict(TRACES)
        if args.trace:
            server.traces["custom"] = args.trace.resolve()
        print(f"Replay desk: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
