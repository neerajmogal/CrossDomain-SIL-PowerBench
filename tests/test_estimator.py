import math
import unittest

from powerbench.control.estimator import SocEstimator


class EstimatorTests(unittest.TestCase):
    def test_constant_current_bias_drift(self):
        """EST-001: 0.5 A extra measured for 60 s consumes 30 As extra estimate."""
        estimator = SocEstimator(10.0, 0.6)
        for _ in range(6000):
            estimator.update(5.5, 0.01)
        expected_truth = 0.5916666666666667
        self.assertLessEqual(abs((estimator.soc - expected_truth) - (-0.0008333333333333334)), 1e-10)

    def test_initial_error_does_not_self_correct(self):
        """EST-002: an open-loop coulomb counter cannot remove initial error."""
        estimator = SocEstimator(10.0, 0.65)
        for _ in range(6000):
            estimator.update(5.0, 0.01)
        self.assertLessEqual(abs(estimator.soc - 0.5916666666666667 - 0.05), 1e-10)

    def test_invalid_input_does_not_corrupt_state(self):
        """NUM-001: failed updates leave the last valid estimate unchanged."""
        estimator = SocEstimator(10.0, 0.6)
        for current, dt in [(math.nan, 0.01), (math.inf, 0.01), (5, 0), (5, -1), (5, math.nan)]:
            with self.subTest(current=current, dt=dt), self.assertRaises(ValueError):
                estimator.update(current, dt)
            self.assertEqual(estimator.soc, 0.6)
        for initial, current in [(0.0, 5), (1.0, -5)]:
            estimator = SocEstimator(10, initial)
            with self.subTest(initial=initial), self.assertRaises(ValueError):
                estimator.update(current, 0.01)
            self.assertEqual(estimator.soc, initial)
        for capacity in (0, -1, math.inf, math.nan):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                SocEstimator(capacity, 0.6)
