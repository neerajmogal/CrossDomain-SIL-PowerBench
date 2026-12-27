"""Outer voltage PI: positive undervoltage error requests battery discharge."""

from dataclasses import dataclass
from powerbench.validation import finite, positive


@dataclass
class VoltageController:
    target_v: float = 96.0
    kp: float = 0.8
    ki: float = 2.0
    max_reference_a: float = 8.0
    integral_a: float = 0.0

    def __post_init__(self):
        for key in ('target_v', 'kp', 'ki', 'max_reference_a'):
            positive(key, getattr(self, key))
        finite('integral_a', self.integral_a)

    def reset(self):
        self.integral_a = 0.0

    def command(self, measured_bus_v, dt_s, enabled=True):
        positive('measured_bus_v', measured_bus_v)
        positive('dt_s', dt_s)
        if type(enabled) is not bool:
            raise ValueError('enabled must be boolean')
        if not enabled:
            self.reset()
            return 0.0
        error = self.target_v - measured_bus_v
        raw = self.kp * error + self.integral_a
        reference = max(-self.max_reference_a, min(self.max_reference_a, raw))
        further = (raw >= self.max_reference_a and error > 0) or (raw <= -self.max_reference_a and error < 0)
        if not further:
            self.integral_a = finite('integral_a', self.integral_a + self.ki * error * dt_s)
        return reference
