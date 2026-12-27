"""Current PI with terminal-voltage feedforward and conditional integration."""

from dataclasses import dataclass
from powerbench.validation import finite, positive


@dataclass
class CurrentController:
    kp: float = 0.70
    ki: float = 16.0
    duty_min: float = 0.05
    duty_max: float = 0.95
    max_reference_a: float = 8.0
    integral_v: float = 0.0

    def __post_init__(self):
        for key in ('kp', 'ki', 'max_reference_a'):
            positive(key, getattr(self, key))
        for key in ('duty_min', 'duty_max', 'integral_v'):
            finite(key, getattr(self, key))
        if not 0 <= self.duty_min < self.duty_max <= 1:
            raise ValueError('invalid duty bounds')

    def reset(self):
        self.integral_v = 0.0

    def command(self, reference_a, measured_a, battery_v, bus_v, path_r, dt_s, enabled=True):
        for key, value in [('reference_a', reference_a), ('measured_a', measured_a), ('battery_v', battery_v)]:
            finite(key, value)
        positive('bus_v', bus_v)
        positive('path_r', path_r)
        positive('dt_s', dt_s)
        reference = max(-self.max_reference_a, min(self.max_reference_a, reference_a))
        if not enabled:
            self.reset()
            return 0.0, reference
        error = reference - measured_a
        raw = (battery_v - path_r * reference - self.kp * error - self.integral_v) / bus_v
        duty = max(self.duty_min, min(self.duty_max, raw))
        driving_further = (raw <= self.duty_min and error > 0) or (raw >= self.duty_max and error < 0)
        if not driving_further:
            self.integral_v = finite('integral_v', self.integral_v + self.ki * error * dt_s)
        return duty, reference
