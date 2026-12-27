"""Independent sampled DC-link supervision and ideal simulated port gating."""

from dataclasses import dataclass
from powerbench.validation import finite, positive


@dataclass(frozen=True)
class BusLimits:
    minimum_v: float = 84.0
    maximum_v: float = 108.0

    def __post_init__(self):
        positive('minimum_v', self.minimum_v)
        positive('maximum_v', self.maximum_v)
        if self.minimum_v >= self.maximum_v:
            raise ValueError('bus limits must be strictly ordered')


class BusSupervisor:
    def __init__(self, limits=None):
        self.limits = limits if limits is not None else BusLimits()
        self.state = 'INIT'
        self.reason = ''

    @property
    def permitted(self):
        return self.state == 'PERMITTED'

    def update(self, measured_v):
        if self.state == 'FAULT':
            return False
        try:
            finite('measured_bus_v', measured_v)
        except ValueError:
            self.state, self.reason = 'FAULT', 'invalid_bus_measurement'
        else:
            if measured_v < self.limits.minimum_v:
                self.state, self.reason = 'FAULT', 'bus_undervoltage'
            elif measured_v > self.limits.maximum_v:
                self.state, self.reason = 'FAULT', 'bus_overvoltage'
            else:
                self.state = 'PERMITTED'
        return self.permitted


def gate_ports(requested_conductance_s, requested_source_a, permitted):
    """Ideal commanded load shedding/source curtailment, not physical isolation."""
    finite('requested_conductance_s', requested_conductance_s)
    finite('requested_source_a', requested_source_a)
    if requested_conductance_s < 0 or type(permitted) is not bool:
        raise ValueError('conductance must be nonnegative and permission boolean')
    return (requested_conductance_s, requested_source_a) if permitted else (0.0, 0.0)
