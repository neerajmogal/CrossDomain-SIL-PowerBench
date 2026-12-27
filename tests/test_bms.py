import math
import unittest
from dataclasses import replace

from powerbench.control.bms import Bms
from powerbench.sil.simulation import load_profile


class BmsTests(unittest.TestCase):
    def test_startup_and_latching(self):
        """BMS-001: valid startup enables; overcurrent trips and cannot self-reset."""
        for name in ('automotive', 'stationary'):
            with self.subTest(profile=name):
                bms = Bms(load_profile(name).limits)
                self.assertEqual(bms.state, 'INIT')
                self.assertFalse(bms.enabled)
                self.assertTrue(bms.update(0, 59.52, 0.6))
                self.assertFalse(bms.update(16, 59.52, 0.6))
                self.assertEqual(bms.reason, 'overcurrent')
                self.assertFalse(bms.update(0, 59.52, 0.6))
                self.assertEqual(bms.state, 'FAULT')
                self.assertEqual(bms.reason, 'overcurrent')

    def test_inclusive_thresholds(self):
        """BMS-002: exact limits permitted, nearest representable outside rejected."""
        limits = load_profile('automotive').limits
        permitted = [(15, 59.52, 0.6), (-15, 59.52, 0.6), (0, 44.8, 0.6),
                     (0, 68.8, 0.6), (0, 59.52, 0.1), (0, 59.52, 0.9)]
        forbidden = [(math.nextafter(15, math.inf), 59.52, 0.6),
                     (math.nextafter(-15, -math.inf), 59.52, 0.6),
                     (0, math.nextafter(44.8, -math.inf), 0.6),
                     (0, math.nextafter(68.8, math.inf), 0.6),
                     (0, 59.52, math.nextafter(0.1, -math.inf)),
                     (0, 59.52, math.nextafter(0.9, math.inf))]
        for values in permitted:
            with self.subTest(permitted=values):
                self.assertTrue(Bms(limits).update(*values))
        for values in forbidden:
            with self.subTest(forbidden=values):
                bms = Bms(limits)
                self.assertFalse(bms.update(*values))
                self.assertEqual(bms.state, 'FAULT')

    def test_nonfinite_measurements_trip(self):
        """NUM-001: a bad sensor value must not escape comparisons as healthy."""
        for index in range(3):
            for invalid in (math.nan, math.inf, -math.inf):
                values = [0, 59.52, 0.6]
                values[index] = invalid
                with self.subTest(index=index, invalid=invalid):
                    bms = Bms(load_profile('automotive').limits)
                    self.assertFalse(bms.update(*values))
                    self.assertEqual(bms.reason, 'nonfinite_measurement')

    def test_invalid_limits_rejected(self):
        limits = load_profile('automotive').limits
        for changes in ({'max_current_a': 0}, {'min_voltage_v': 70}, {'min_soc': 0.95}, {'max_soc': math.nan}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(limits, **changes)
