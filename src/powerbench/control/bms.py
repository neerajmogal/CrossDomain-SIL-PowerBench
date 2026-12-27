"""Sampled demonstration BMS. FAULT is latched until a new Bms is constructed."""

from dataclasses import dataclass
import math
from powerbench.validation import finite, positive, soc_value


@dataclass(frozen=True)
class Limits:
    max_current_a: float
    min_voltage_v: float
    max_voltage_v: float
    min_soc: float
    max_soc: float

    def __post_init__(self):
        positive('max_current_a', self.max_current_a)
        for name in ('min_voltage_v', 'max_voltage_v'):
            finite(name, getattr(self, name))
        soc_value('min_soc', self.min_soc)
        soc_value('max_soc', self.max_soc)
        if self.min_voltage_v >= self.max_voltage_v or self.min_soc >= self.max_soc:
            raise ValueError('limits must be strictly ordered')


class Bms:
    def __init__(self, limits):
        self.limits = limits
        self.state = 'INIT'
        self.reason = ''

    @property
    def enabled(self):
        return self.state == 'ENABLED'

    def trip(self, reason):
        if self.state != 'FAULT':
            self.state, self.reason = 'FAULT', reason

    def update(self, current_a, voltage_v, estimated_soc):
        if self.state == 'FAULT':
            return False
        values = (current_a, voltage_v, estimated_soc)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
            self.trip('nonfinite_measurement')
        elif abs(current_a) > self.limits.max_current_a:
            self.trip('overcurrent')
        elif not self.limits.min_voltage_v <= voltage_v <= self.limits.max_voltage_v:
            self.trip('voltage_out_of_window')
        elif not self.limits.min_soc <= estimated_soc <= self.limits.max_soc:
            self.trip('soc_out_of_window')
        else:
            self.state = 'ENABLED'
        return self.enabled
