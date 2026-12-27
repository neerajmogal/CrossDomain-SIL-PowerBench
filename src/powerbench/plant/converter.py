"""Original averaged half bridge with RL dynamics and passive zero-current events."""

from dataclasses import dataclass
import math
from powerbench.plant.battery import advance, terminal_voltage
from powerbench.validation import finite, positive


@dataclass(frozen=True)
class ConverterParameters:
    bus_v: float = 96.0
    inductance_h: float = 0.01
    resistance_ohm: float = 0.10

    def __post_init__(self):
        for field in ('bus_v', 'inductance_h', 'resistance_ohm'):
            positive(field, getattr(self, field))


def advance_converter(parameters, battery_parameters, battery, current_a, duty, dt_s, enabled=True):
    """Integrate held-duty RL current, then battery using interval mean current.

    Returns battery state, inductor current, and signed interval energy/charge.
    The internal battery source is frozen for this step. Passive conduction is
    stopped at its computed zero-current event, never by erasing stored energy.
    """
    finite('current_a', current_a)
    finite('duty', duty)
    positive('dt_s', dt_s)
    if not 0 <= duty <= 1:
        raise ValueError('duty must be in [0, 1]')
    if type(enabled) is not bool:
        raise ValueError('enabled must be boolean')
    source_v = terminal_voltage(battery_parameters, battery, 0.0)
    if not 0 < source_v < parameters.bus_v:
        raise ValueError('converter requires internal source between ground and bus')
    total_r = battery_parameters.r0_ohm + parameters.resistance_ohm
    tau = parameters.inductance_h / total_r
    conduction_s = dt_s
    passive_stop = False
    if not enabled:
        duty = 1.0 if current_a > 0 else 0.0
        if current_a == 0:
            conduction_s = 0.0
            passive_stop = True
    equilibrium_a = (source_v - duty * parameters.bus_v) / total_r
    if not enabled and current_a != 0:
        zero_s = tau * math.log1p(-current_a / equilibrium_a)
        if zero_s <= dt_s:
            conduction_s = zero_s
            passive_stop = True
    delta = current_a - equilibrium_a
    a = math.exp(-conduction_s / tau)
    one_minus_a = -math.expm1(-conduction_s / tau)
    one_minus_a2 = -math.expm1(-2 * conduction_s / tau)
    next_a = equilibrium_a + delta * a if conduction_s else current_a
    charge_as = equilibrium_a * conduction_s + delta * tau * one_minus_a
    squared_as = math.fsum((equilibrium_a**2 * conduction_s,
                            2 * equilibrium_a * delta * tau * one_minus_a,
                            delta**2 * tau * 0.5 * one_minus_a2))
    if passive_stop:
        next_a = 0.0
    # Round-off in an analytically nonnegative integral can be tiny and negative.
    if -1e-12 < squared_as < 0:
        squared_as = 0.0
    if squared_as < 0:
        raise ValueError('negative current-squared integral')
    battery_energy = source_v * charge_as - battery_parameters.r0_ohm * squared_as
    bus_energy = duty * parameters.bus_v * charge_as
    loss = parameters.resistance_ohm * squared_as
    internal_loss = battery_parameters.r0_ohm * squared_as
    delta_inductor = 0.5 * parameters.inductance_h * (next_a**2 - current_a**2)
    metrics = dict(charge_as=charge_as, mean_current_a=charge_as / dt_s,
                   battery_terminal_energy_j=battery_energy, bus_energy_j=bus_energy,
                   path_loss_j=loss, battery_internal_loss_j=internal_loss,
                   inductor_energy_change_j=delta_inductor,
                   energy_residual_j=battery_energy - bus_energy - loss - delta_inductor,
                   effective_duty=duty, conduction_s=conduction_s)
    for key, value in metrics.items():
        finite(key, value)
    finite('next_current_a', next_a)
    return advance(battery_parameters, battery, charge_as / dt_s, dt_s), next_a, metrics
