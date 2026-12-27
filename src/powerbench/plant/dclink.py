"""Coupled averaged inductor/DC-link midpoint model with passive zero events."""

from dataclasses import dataclass
import math

from powerbench.plant.battery import advance, terminal_voltage
from powerbench.validation import finite, positive


@dataclass(frozen=True)
class DcLinkParameters:
    capacitance_f: float = 0.10
    inductance_h: float = 0.010
    resistance_ohm: float = 0.10

    def __post_init__(self):
        for key in ('capacitance_f', 'inductance_h', 'resistance_ohm'):
            positive(key, getattr(self, key))


def advance_dclink(parameters, battery_parameters, battery, current_a, bus_v,
                   duty, conductance_s, source_a, dt_s, enabled=True):
    """Return battery, inductor current, capacitor voltage and interval metrics.

    E and the port inputs are held. Energies use midpoint quadrature, including
    split passive conduction when current reaches zero. No artificial bus clamp.
    """
    for key, value in (('current_a', current_a), ('duty', duty),
                       ('conductance_s', conductance_s), ('source_a', source_a)):
        finite(key, value)
    positive('bus_v', bus_v)
    positive('dt_s', dt_s)
    if not 0 <= duty <= 1 or conductance_s < 0:
        raise ValueError('duty must be in [0,1] and conductance nonnegative')
    if type(enabled) is not bool:
        raise ValueError('enabled must be boolean')
    source_v = terminal_voltage(battery_parameters, battery, 0.0)
    if not 0 < source_v < bus_v:
        raise ValueError('DC-link model requires internal battery source below bus')
    total_r = battery_parameters.r0_ohm + parameters.resistance_ohm
    if not enabled:
        duty = 1.0 if current_a > 0 else 0.0

    def solve(h, initial_i, initial_v, connected):
        if connected:
            a = 1 + h * total_r / (2 * parameters.inductance_h)
            b = h * duty / (2 * parameters.inductance_h)
            c = -h * duty / (2 * parameters.capacitance_f)
            d = 1 + h * conductance_s / (2 * parameters.capacitance_f)
            ri = initial_i + h * source_v / (2 * parameters.inductance_h)
            rv = initial_v + h * source_a / (2 * parameters.capacitance_f)
            determinant = a * d - b * c
            mean_i = (ri * d - b * rv) / determinant
            mean_v = (a * rv - c * ri) / determinant
        else:
            mean_i = 0.0
            mean_v = (initial_v + h * source_a / (2 * parameters.capacitance_f)) / (1 + h * conductance_s / (2 * parameters.capacitance_f))
        return 2 * mean_i - initial_i, 2 * mean_v - initial_v, mean_i, mean_v

    connected = enabled or current_a != 0
    next_i, next_v, mean_i, mean_v = solve(dt_s, current_a, bus_v, connected)
    conduction_s = dt_s if connected else 0.0
    segments = [(dt_s, mean_i, mean_v)]
    if not enabled and current_a != 0 and current_a * next_i <= 0:
        # Locate the zero-current event of the discrete midpoint trajectory.
        low, high = 0.0, dt_s
        for _ in range(60):
            midpoint = (low + high) / 2
            candidate, _, _, _ = solve(midpoint, current_a, bus_v, True)
            if candidate * current_a > 0:
                low = midpoint
            else:
                high = midpoint
        conduction_s = (low + high) / 2
        _, event_v, _, mean_v = solve(conduction_s, current_a, bus_v, True)
        # Use the exact endpoint constraint after the root was located.
        mean_i = current_a / 2
        remainder = dt_s - conduction_s
        next_i, next_v, _, rest_mean_v = solve(remainder, 0.0, event_v, False)
        segments = [(conduction_s, mean_i, mean_v), (remainder, 0.0, rest_mean_v)]

    charge = math.fsum(h * i for h, i, v in segments)
    squared = math.fsum(h * i * i for h, i, v in segments)
    bus_energy = math.fsum(h * duty * i * v for h, i, v in segments)
    source_energy = math.fsum(h * source_a * v for h, i, v in segments)
    load_energy = math.fsum(h * conductance_s * v * v for h, i, v in segments)
    battery_energy = source_v * charge - battery_parameters.r0_ohm * squared
    path_loss = parameters.resistance_ohm * squared
    delta_l = parameters.inductance_h * (next_i**2 - current_a**2) / 2
    delta_c = parameters.capacitance_f * (next_v**2 - bus_v**2) / 2
    metrics = dict(charge_as=charge, mean_current_a=charge / dt_s,
                   battery_terminal_energy_j=battery_energy, bus_energy_j=bus_energy,
                   source_energy_j=source_energy, load_energy_j=load_energy,
                   path_loss_j=path_loss, battery_internal_loss_j=battery_parameters.r0_ohm * squared,
                   inductor_energy_change_j=delta_l, capacitor_energy_change_j=delta_c,
                   energy_residual_j=battery_energy + source_energy - load_energy - path_loss - delta_l - delta_c,
                   bus_energy_residual_j=bus_energy + source_energy - load_energy - delta_c,
                   effective_duty=duty, conduction_s=conduction_s)
    for key, value in metrics.items():
        finite(key, value)
    finite('next_current_a', next_i)
    positive('next_bus_v', next_v)
    updated = advance(battery_parameters, battery, charge / dt_s, dt_s)
    next_source_v = terminal_voltage(battery_parameters, updated, 0.0)
    if not 0 < next_source_v < next_v:
        raise ValueError('DC-link fell outside boost-domain validity; no clipping applied')
    return updated, next_i, next_v, metrics
