"""Coulomb-counting estimator; no plant-truth or voltage correction input."""

from dataclasses import dataclass
from powerbench.validation import finite, positive, soc_value


@dataclass
class SocEstimator:
    capacity_ah: float
    soc: float

    def __post_init__(self):
        positive('capacity_ah', self.capacity_ah)
        soc_value('estimated_soc', self.soc)

    def update(self, measured_current_a, dt_s):
        finite('measured_current_a', measured_current_a)
        positive('dt_s', dt_s)
        candidate = self.soc - measured_current_a * dt_s / (3600.0 * self.capacity_ah)
        self.soc = soc_value('estimated_soc', candidate)
        return self.soc
