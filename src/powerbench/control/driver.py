"""Reversible sampled driver model; feedback is not electrical isolation."""
import math


class SwitchingDriver:
    def __init__(self):
        self.actual = False
        self.target = False
        self.changed = 0.0
        self.duty = 0.0
        self.mismatch_since = None
        self.fault = False

    def apply(self, t, target, duty, delay, stuck=False, bad_feedback=False):
        if (type(target) is not bool or type(stuck) is not bool or
            type(bad_feedback) is not bool or
            not all(math.isfinite(x) for x in (t, duty, delay)) or
            t < 0 or delay < 0 or not 0 <= duty <= 1):
            raise ValueError('invalid driver interface')
        if target != self.target:
            self.target, self.changed = target, t
        if not stuck:
            if t-self.changed >= delay-1e-12:
                self.actual = target
            if self.actual and target:
                self.duty = duty
            # Disable pending holds the last PWM, rather than applying duty=0.
        feedback = not self.actual if bad_feedback else self.actual
        if feedback == target:
            self.mismatch_since = None
        else:
            if self.mismatch_since is None:
                self.mismatch_since = t
            if t-self.mismatch_since >= .005-1e-12:
                self.fault = True
        return self.actual, self.duty, feedback, self.fault
