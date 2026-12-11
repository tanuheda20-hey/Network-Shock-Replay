import json
from pathlib import Path
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from desk import Desk, SCENARIOS, TRACES


class QuietDesk(Desk):
    def log_message(self, format, *args):
        pass


class DeskScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietDesk)
        cls.server.traces = dict(TRACES)
        cls.server.traces["custom"] = TRACES["home"]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def get(self, params=None):
        url = self.base + "/replay"
        if params:
            url += "?" + urlencode(params)
        with urlopen(url) as response:
            return json.loads(response.read())

    def test_existing_lesson_and_frontend_assets_are_served(self):
        for route in ("/", "/desk.css", "/replay.js", "/player.js",
                      "/media/training-ground.mp4", "/media/training-ground-low.mp4"):
            with self.subTest(route=route):
                with urlopen(self.base + route) as response:
                    self.assertEqual(response.status, 200)
                    self.assertTrue(response.read())

    def test_menu_lists_all_six_scenarios(self):
        menu = self.get()
        self.assertEqual({scenario["id"] for scenario in menu["scenarios"]}, set(SCENARIOS))
        self.assertEqual(len(menu["scenarios"]), 6)
        self.assertIn("home", menu["traces"])

    def test_each_scenario_routes_to_its_own_csv(self):
        for scenario_id, scenario in SCENARIOS.items():
            with self.subTest(scenario=scenario_id):
                result = self.get({"clip": "football", "source": f"scenario:{scenario_id}"})
                self.assertEqual(result["experiment"]["source"]["id"], scenario_id)
                self.assertEqual(result["experiment"]["source"]["file"], scenario["file"])
                self.assertEqual(result["scenario_id"], scenario_id)
                repeated = self.get({"clip": "football", "source": f"scenario:{scenario_id}"})
                self.assertEqual(result["experiment"], repeated["experiment"])

    def test_unknown_scenario_returns_error_without_fallback(self):
        with self.assertRaises(HTTPError) as caught:
            self.get({"clip": "football", "source": "scenario:missing"})
        self.assertEqual(caught.exception.code, 400)
        try:
            body = json.loads(caught.exception.read())
            self.assertIn("Unknown network scenario", body["error"])
        finally:
            caught.exception.close()

    def test_normal_and_custom_trace_requests_are_preserved(self):
        normal = self.get({"clip": "football", "trace": "evening"})
        custom = self.get({"clip": "football", "source": "trace:custom"})
        self.assertEqual(normal["experiment"]["source"]["id"], "evening")
        self.assertEqual(custom["experiment"]["source"]["id"], "custom")
        self.assertEqual(normal["experiment"]["source"]["file"], "evening.csv")
        self.assertEqual(custom["experiment"]["source"]["file"], "home.csv")

    def test_unknown_trace_returns_error_without_fallback(self):
        with self.assertRaises(HTTPError) as caught:
            self.get({"clip": "football", "trace": "not-a-trace"})
        try:
            self.assertEqual(caught.exception.code, 400)
            body = json.loads(caught.exception.read())
            self.assertIn("Unknown network trace", body["error"])
        finally:
            caught.exception.close()

    def test_ui_wires_scenario_request_and_experiment_download(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "web" / "index.html").read_text(encoding="utf-8")
        script = (root / "web" / "replay.js").read_text(encoding="utf-8")
        self.assertIn('id="scenario"', html)
        self.assertIn('id="scenario-description"', html)
        self.assertIn('`scenario:${scenario}`', script)
        self.assertIn('id="download-experiment"', html)
        self.assertIn('JSON.stringify(replayData.experiment', script)
        self.assertIn("recovery:", script)
        self.assertIn("signal_loss:", script)

    def test_shocks_use_actual_trace_timestamps_rates_and_types(self):
        result = self.get({"clip": "football", "source": "scenario:metro-tunnel"})
        events = result["shocks"]
        self.assertTrue(events)
        self.assertIn("signal_loss", {event["type"] for event in events})
        self.assertIn("recovery", {event["type"] for event in events})
        self.assertTrue(all(event["time_s"] in [time for time, _ in result["network"]] for event in events))
        self.assertTrue(all("from_kbps" in event and "to_kbps" in event for event in events))
        collapse = self.get({"clip": "football", "source": "scenario:bandwidth-collapse"})
        self.assertIn(120, [event["time_s"] for event in collapse["shocks"] if event["type"] == "recovery"])

    def test_policy_comparison_metrics_and_experiment_json_are_real_and_repeatable(self):
        params = {"clip": "football", "source": "scenario:bandwidth-collapse"}
        first = self.get(params)
        second = self.get(params)
        experiment = first["experiment"]
        self.assertEqual(experiment, second["experiment"])
        self.assertEqual(experiment["results"]["baseline"]["summary"], first["baseline"]["summary"])
        self.assertEqual(experiment["results"]["adaptive"]["summary"], first["candidate"]["summary"])
        for key in ("quality", "transferred_mb", "quality_per_mb", "rebuffer_ratio",
                    "rebuffering_s", "startup_s", "bitrate_changes"):
            self.assertIn(key, first["baseline"]["summary"])
            self.assertIn(key, first["candidate"]["summary"])
        self.assertTrue(experiment["source"]["sha256"])
        self.assertTrue(experiment["clip"]["sha256"])
        self.assertEqual(experiment["simulation"]["policy_comparison_uses_identical_trace"], True)
        self.assertEqual(first["baseline"]["summary"]["startup_s"], first["baseline"]["playback_start"])
        self.assertEqual(json.loads(json.dumps(experiment)), experiment)
        self.assertEqual(len(experiment["experiment_id"]), 16)


if __name__ == "__main__":
    unittest.main()
