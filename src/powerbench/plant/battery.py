"""One-RC equivalent circuit derived from charge conservation and circuit laws.

Positive current discharges. OCV is an invented linear relationship, not a fit.
Parameters R0 and Rp are pack resistances; Cp is the pack equivalent capacitance.
"""

from dataclasses import dataclass
import math

from powerbench.validation import finite, positive, soc_value


@dataclass(frozen=True)
class BatteryParameters:
    series_cells: int
    capacity_ah: float
    r0_ohm: float
    rp_ohm: float
    cp_f: float

    def __post_init__(self):
        if type(self.series_cells) is not int or self.series_cells <= 0:
            raise ValueError('series_cells must be a positive integer')
        for name in ('capacity_ah', 'r0_ohm', 'rp_ohm', 'cp_f'):
            positive(name, getattr(self, name))


@dataclass(frozen=True)
class BatteryState:
    soc: float
    polarization_v: float = 0.0

    def __post_init__(self):
        soc_value('soc', self.soc)
        finite('polarization_v', self.polarization_v)


def terminal_voltage(parameters, state, current_a):
    finite('current_a', current_a)
    ocv_v = parameters.series_cells * (3.0 + 1.2 * state.soc)
    return finite('terminal_voltage', ocv_v - current_a * parameters.r0_ohm - state.polarization_v)


def advance(parameters, state, current_a, dt_s):
    """Return the next state for constant current over dt; reject domain crossing."""
    finite('current_a', current_a)
    positive('dt_s', dt_s)
    tau_s = positive('RC time constant', parameters.rp_ohm * parameters.cp_f)
    fraction = -math.expm1(-dt_s / tau_s)
    vp = state.polarization_v + fraction * (parameters.rp_ohm * current_a - state.polarization_v)
    z = state.soc - current_a * dt_s / (3600.0 * parameters.capacity_ah)
    return BatteryState(z, vp)
