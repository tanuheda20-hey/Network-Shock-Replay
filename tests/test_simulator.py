from pathlib import Path
import unittest

from clips import Clip, Segment, read_clips
from policy import State, baseline, choose_level
from sim import replay
from trace import Trace, read_trace


class TraceTests(unittest.TestCase):
    def test_rate_at_a_boundary_uses_the_new_sample(self):
        trace = Trace((0.0, 10.0), (100.0, 1000.0))
        self.assertEqual(trace.rate_at(10.0), 1000.0)
        self.assertEqual(trace.finish(10.0, 1000.0), 11.0)


class ReplayTests(unittest.TestCase):
    def test_buffer_is_consumed_once_while_playing(self):
        segment = Segment(.5, (50.0, 60.0, 70.0, 80.0, 90.0))
        clip = Clip("probe", (segment, segment, segment))
        play = replay(clip, Trace((0.0,), (3000.0,)), lambda state: 2)
        self.assertEqual(play.startup, 2.0)
        self.assertEqual(play.playback_start, 4.0)
        self.assertEqual(play.steps[2].buffer_s, 10.0)
        self.assertEqual(play.steps[2].stall_s, 0.0)

    def test_adaptive_policy_differs_from_baseline_when_quality_has_plateaued(self):
        state = State(5, .2, (50.0, 70.0, 84.0, 92.0, 96.0), 12.0,
                      (9000.0, 9000.0, 9000.0), 3)
        self.assertEqual(baseline(state), 4)
        self.assertEqual(choose_level(state), 3)

    def test_bundled_replays_remain_valid(self):
        root = Path(__file__).resolve().parents[1]
        clip = read_clips(root / "data" / "clips.json")["football"]
        trace = read_trace(root / "data" / "traces" / "mobile.csv")
        play = replay(clip, trace, choose_level)
        self.assertEqual(len(play.steps), 150)
        self.assertTrue(all(0 <= step.level < 5 for step in play.steps))


if __name__ == "__main__":
    unittest.main()
