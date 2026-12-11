import unittest

from policy import State, choose_level


class AdaptivePolicyTests(unittest.TestCase):
    quality = (20, 40, 60, 80, 95)

    def state(self, rates, buffer=12, previous=1, levels=(1, 1), index=10):
        return State(index, .5, self.quality, buffer, tuple(rates), previous,
                     tuple(3.0 for _ in rates), tuple(levels))

    def test_stable_bandwidth_allows_single_rung_upshift(self):
        result = choose_level(self.state([4000] * 5, previous=1, levels=(1, 1)))
        self.assertEqual(result, 2)

    def test_sudden_bandwidth_drop_downshifts_immediately(self):
        result = choose_level(self.state([6000, 6000, 6000, 500], previous=4))
        self.assertLess(result, 4)

    def test_fluctuating_bandwidth_holds_current_level(self):
        result = choose_level(self.state([2200, 5000, 2400, 5200, 2300], previous=1))
        self.assertEqual(result, 1)

    def test_low_buffer_uses_safest_level(self):
        result = choose_level(self.state([8000] * 5, buffer=2, previous=3))
        self.assertEqual(result, 0)

    def test_network_recovery_climbs_gradually(self):
        result = choose_level(self.state([4000] * 5, previous=0, levels=(0, 0)))
        self.assertEqual(result, 1)

    def test_repeated_switching_is_blocked_by_cooldown(self):
        result = choose_level(self.state([4000] * 5, previous=1, levels=(2, 1)))
        self.assertEqual(result, 1)


if __name__ == '__main__':
    unittest.main()
