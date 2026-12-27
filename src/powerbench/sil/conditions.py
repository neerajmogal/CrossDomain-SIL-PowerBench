"""Documented synthetic sensitivity settings and continuous periodic errors."""

from dataclasses import dataclass
import math
from powerbench.validation import finite, positive


@dataclass(frozen=True)
class SensitivityCondition:
    name: str = 'nominal'
    l_scale: float = 1.0
    c_scale: float = 1.0
    resistance_scale: float = 1.0
    load_scale: float = 1.0
    current_bias_a: float = 0.0
    bus_bias_v: float = 0.0
    current_ripple_a: float = 0.0
    bus_ripple_v: float = 0.0
    reference_limit_a: float = 8.0

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name or not self.name.replace('_', '').isalnum():
            raise ValueError('condition name must be a nonempty alphanumeric/underscore string')
        for key in ('l_scale', 'c_scale', 'resistance_scale', 'load_scale', 'reference_limit_a'):
            positive(key, getattr(self, key))
        if self.reference_limit_a > 8:
            raise ValueError('sensitivity request limit cannot exceed 8 A')
        for key in ('current_bias_a', 'bus_bias_v', 'current_ripple_a', 'bus_ripple_v'):
            finite(key, getattr(self, key))
        if self.current_ripple_a < 0 or self.bus_ripple_v < 0:
            raise ValueError('ripple amplitudes must be nonnegative')

    def errors(self, time_s):
        finite('time_s', time_s)
        if time_s < 0:
            raise ValueError('time_s must be nonnegative')
        return (self.current_bias_a + self.current_ripple_a * math.sin(2 * math.pi * 37 * time_s),
                self.bus_bias_v + self.bus_ripple_v * math.sin(2 * math.pi * 23 * time_s))


CONDITIONS = (
    SensitivityCondition(),
    SensitivityCondition('l_low', l_scale=0.8),
    SensitivityCondition('l_high', l_scale=1.2),
    SensitivityCondition('c_low', c_scale=0.8),
    SensitivityCondition('c_high', c_scale=1.2),
    SensitivityCondition('resistive_low', resistance_scale=0.8, load_scale=0.9),
    SensitivityCondition('resistive_high', resistance_scale=1.2, load_scale=1.1),
    SensitivityCondition('sensors_positive', current_bias_a=0.1, bus_bias_v=0.25, current_ripple_a=0.05, bus_ripple_v=0.1),
    SensitivityCondition('sensors_negative', current_bias_a=-0.1, bus_bias_v=-0.25, current_ripple_a=0.05, bus_ripple_v=0.1),
    SensitivityCondition('combined_fast', l_scale=0.8, c_scale=0.8, resistance_scale=0.8, load_scale=0.9,
                         current_bias_a=0.1, bus_bias_v=-0.25, current_ripple_a=0.05, bus_ripple_v=0.1),
    SensitivityCondition('combined_slow', l_scale=1.2, c_scale=1.2, resistance_scale=1.2, load_scale=1.1,
                         current_bias_a=-0.1, bus_bias_v=0.25, current_ripple_a=0.05, bus_ripple_v=0.1),
)
