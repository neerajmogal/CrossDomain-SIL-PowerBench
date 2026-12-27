import math
import unittest
from dataclasses import replace

from powerbench.sil.simulation import CurrentBias, load_profile, simulate


class SilTests(unittest.TestCase):
    def test_nominal_both_profiles_and_directions(self):
        """SIL-001: independently integrate logged applied current over the run."""
        for name, capacity in [('automotive', 10), ('stationary', 20)]:
            for current in (0.0, 5.0, -5.0):
                with self.subTest(profile=name, current=current):
                    rows, summary = simulate(load_profile(name), current)
                    self.assertEqual(len(rows), 6001)
                    self.assertEqual(rows[0]['time_s'], 0)
                    self.assertEqual(rows[-1]['time_s'], 60)
                    self.assertIsNone(rows[-1]['interval_current_a'])
                    self.assertEqual(rows[0]['previous_applied_current_a'], 0)
                    self.assertEqual(rows[0]['state'], 'ENABLED')
                    self.assertTrue(all(r['state'] == 'ENABLED' for r in rows))
                    applied_as = math.fsum(r['interval_current_a'] * 0.01 for r in rows[:-1])
                    self.assertLessEqual(abs(applied_as - current * 60), 1e-10)
                    self.assertLessEqual(abs(summary['final_true_soc'] - (0.6 - applied_as / (3600 * capacity))), 1e-10)
                    self.assertLessEqual(abs(summary['estimator_error']), 1e-10)
                    self.assertEqual(summary['trip_time_s'], None)

    def test_bias_including_terminal_estimator_sample(self):
        """EST-001: 6000 measured intervals, final sample included exactly once."""
        for name, expected in [('automotive', -0.0008333333333333334), ('stationary', -0.0004166666666666667)]:
            with self.subTest(profile=name):
                rows, summary = simulate(load_profile(name), 5, CurrentBias(0.5))
                self.assertLessEqual(abs(summary['estimator_error'] - expected), 1e-10)
                self.assertEqual(rows[-1]['measured_current_a'], 5.5)
                self.assertLessEqual(abs(summary['applied_charge_as'] - 300), 1e-10)

    def test_overcurrent_trip_timing_and_latch_after_fault_clears(self):
        """BMS-001: 10 ms transient sensor fault at 1 s; no auto-recovery."""
        for name in ('automotive', 'stationary'):
            with self.subTest(profile=name):
                rows, summary = simulate(load_profile(name), 5, CurrentBias(20, 1.0, 1.01))
                first_fault = next(r for r in rows if r['state'] == 'FAULT')
                self.assertGreaterEqual(first_fault['time_s'], 1.0)
                self.assertLessEqual(first_fault['time_s'] - 1.0, 0.01)
                self.assertEqual(first_fault['interval_current_a'], 0)
                self.assertEqual(first_fault['reason'], 'overcurrent')
                self.assertTrue(all(r['state'] == 'FAULT' for r in rows if r['time_s'] >= 1.0))
                self.assertEqual(rows[-1]['measured_current_a'], 0)
                self.assertLessEqual(abs(summary['applied_charge_as'] - 5.0), 1e-10)

    def test_startup_fault_never_applies_current(self):
        """SIL-002: a fault already present at t=0 blocks initial current."""
        rows, summary = simulate(load_profile('automotive'), 5, CurrentBias(20))
        self.assertEqual(summary['trip_time_s'], 0)
        self.assertEqual(summary['applied_charge_as'], 0)
        self.assertTrue(all(r['interval_current_a'] == 0 for r in rows[:-1]))
        self.assertEqual(summary['final_true_soc'], 0.6)

    def test_profile_and_scenario_validation(self):
        """NUM-001: invalid duration/sample ratios and fault inputs are explicit."""
        p = load_profile('automotive')
        for changes in ({'dt_s': 0}, {'dt_s': math.nan}, {'duration_s': -1}, {'duration_s': 0.015}, {'synthetic': False}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(p, **changes)
        for args in [(math.nan,), (0.5, -1), (0.5, 1, 0)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                CurrentBias(*args)
        with self.assertRaises(ValueError):
            simulate(p, math.inf)
