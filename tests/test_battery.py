import math
import unittest
from dataclasses import replace

from powerbench.plant.battery import BatteryParameters, BatteryState, advance, terminal_voltage
from powerbench.sil.simulation import load_profile


class BatteryTests(unittest.TestCase):
    def test_discharge_charge_accounting(self):
        """BAT-001: independent constant-current charge budgets in both profiles."""
        for name, expected in [('automotive', 0.5916666666666667), ('stationary', 0.5958333333333333)]:
            with self.subTest(profile=name):
                p = load_profile(name)
                state = BatteryState(0.6)
                for _ in range(6000):
                    state = advance(p.battery, state, 5.0, 0.01)
                self.assertLessEqual(abs(state.soc - expected), 1e-10)

    def test_charging_sign_and_charge_budget(self):
        """BAT-002: negative current increases charge without changing convention."""
        for name, expected in [('automotive', 0.6083333333333333), ('stationary', 0.6041666666666666)]:
            with self.subTest(profile=name):
                p = load_profile(name)
                state = BatteryState(0.6)
                for _ in range(6000):
                    state = advance(p.battery, state, -5.0, 0.01)
                self.assertLessEqual(abs(state.soc - expected), 1e-10)

    def test_rest_relaxation(self):
        """BAT-003: one time constant decays initial polarization to 1/e."""
        for name in ('automotive', 'stationary'):
            with self.subTest(profile=name):
                p = load_profile(name)
                state = BatteryState(0.6, 0.2)
                for _ in range(2000):
                    state = advance(p.battery, state, 0.0, 0.01)
                self.assertLessEqual(abs(state.soc - 0.6), 1e-12)
                self.assertLessEqual(abs(state.polarization_v - 0.2 / math.e), 1e-10)

    def test_terminal_voltage(self):
        """BAT-004: hand-calculated pack voltage and ohmic current sign."""
        p = load_profile('automotive')
        state = BatteryState(0.6)
        self.assertLessEqual(abs(terminal_voltage(p.battery, state, 5.0) - 59.12), 1e-10)
        self.assertLessEqual(abs(terminal_voltage(p.battery, state, -5.0) - 59.92), 1e-10)

    def test_forced_current_polarization(self):
        """BAT-005: independent one-time-constant forced response, both directions."""
        p = load_profile('automotive')
        for current, expected in [(5.0, 0.2 * (1 - 1 / math.e)), (-5.0, -0.2 * (1 - 1 / math.e))]:
            with self.subTest(current=current):
                state = BatteryState(0.6)
                for _ in range(2000):
                    state = advance(p.battery, state, current, 0.01)
                self.assertLessEqual(abs(state.polarization_v - expected), 1e-10)

    def test_invalid_inputs_and_domain_crossing(self):
        """NUM-001: errors are explicit, and immutable plant state is preserved."""
        p = load_profile('automotive').battery
        for name in ('capacity_ah', 'r0_ohm', 'rp_ohm', 'cp_f'):
            for value in (0.0, -1.0, math.nan, math.inf, -math.inf, True):
                with self.subTest(parameter=name, value=value), self.assertRaises(ValueError):
                    replace(p, **{name: value})
        for value in (0, -1, 1.5, True):
            with self.subTest(cells=value), self.assertRaises(ValueError):
                replace(p, series_cells=value)
        for value in (math.nan, math.inf, -0.01, 1.01):
            with self.subTest(soc=value), self.assertRaises(ValueError):
                BatteryState(value)
        for dt in (0, -1, math.nan, math.inf):
            with self.subTest(dt=dt), self.assertRaises(ValueError):
                advance(p, BatteryState(0.6), 5, dt)
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(current=value), self.assertRaises(ValueError):
                advance(p, BatteryState(0.6), value, 0.01)
            with self.subTest(voltage_current=value), self.assertRaises(ValueError):
                terminal_voltage(p, BatteryState(0.6), value)
            with self.subTest(polarization=value), self.assertRaises(ValueError):
                BatteryState(0.6, value)
        for state, current in [(BatteryState(0.0), 5), (BatteryState(1.0), -5)]:
            with self.subTest(state=state), self.assertRaises(ValueError):
                advance(p, state, current, 0.01)
