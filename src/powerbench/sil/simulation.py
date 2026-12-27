"""Fixed-step SIL with end-of-interval ideal current measurements.

A terminal sample closes the last estimator interval. Final CSV interval current
is None because no future interval is simulated at that timestamp.
"""

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path

from powerbench.control.bms import Bms, Limits
from powerbench.control.estimator import SocEstimator
from powerbench.plant.battery import BatteryParameters, BatteryState, advance, terminal_voltage
from powerbench.validation import finite, positive, soc_value

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Profile:
    name: str
    synthetic: bool
    battery: BatteryParameters
    initial_soc: float
    initial_estimated_soc: float
    initial_polarization_v: float
    dt_s: float
    duration_s: float
    limits: Limits

    def __post_init__(self):
        if self.synthetic is not True:
            raise ValueError('only explicitly synthetic profiles are supported')
        soc_value('initial_soc', self.initial_soc)
        soc_value('initial_estimated_soc', self.initial_estimated_soc)
        finite('initial_polarization_v', self.initial_polarization_v)
        positive('dt_s', self.dt_s)
        positive('duration_s', self.duration_s)
        ratio = self.duration_s / self.dt_s
        if not math.isfinite(ratio) or not math.isclose(ratio, round(ratio), rel_tol=0, abs_tol=1e-9):
            raise ValueError('duration_s must be an integer multiple of dt_s')
        if ratio > 1_000_000:
            raise ValueError('demo run is limited to 1,000,000 intervals')


def load_profile(name):
    if name not in ('automotive', 'stationary'):
        raise ValueError('unknown profile')
    data = json.loads((ROOT / 'configs' / f'{name}.json').read_text(encoding='utf-8'))
    data['battery'] = BatteryParameters(**data['battery'])
    data['limits'] = Limits(**data['limits'])
    return Profile(**data)


@dataclass(frozen=True)
class CurrentBias:
    bias_a: float = 0.0
    start_s: float = 0.0
    end_s: float | None = None

    def __post_init__(self):
        finite('bias_a', self.bias_a)
        finite('start_s', self.start_s)
        if self.start_s < 0:
            raise ValueError('start_s must be nonnegative')
        if self.end_s is not None:
            finite('end_s', self.end_s)
            if self.end_s <= self.start_s:
                raise ValueError('end_s must follow start_s')

    def at(self, time_s):
        return self.bias_a if time_s >= self.start_s and (self.end_s is None or time_s < self.end_s) else 0.0


def simulate(profile, requested_current_a, fault=None):
    finite('requested_current_a', requested_current_a)
    fault = fault if fault is not None else CurrentBias()
    state = BatteryState(profile.initial_soc, profile.initial_polarization_v)
    estimator = SocEstimator(profile.battery.capacity_ah, profile.initial_estimated_soc)
    bms = Bms(profile.limits)
    previous_current = 0.0
    rows = []
    trip_time = None
    steps = round(profile.duration_s / profile.dt_s)
    for k in range(steps + 1):
        t = k * profile.dt_s
        measured_current = previous_current + fault.at(t)
        measured_voltage = terminal_voltage(profile.battery, state, previous_current)
        if k:
            try:
                estimator.update(measured_current, profile.dt_s)
            except ValueError:
                bms.trip('estimator_domain_error')
        bms.update(measured_current, measured_voltage, estimator.soc)
        if bms.state == 'FAULT' and trip_time is None:
            trip_time = t
        applied = (requested_current_a if bms.enabled else 0.0) if k < steps else None
        rows.append(dict(time_s=t, true_soc=state.soc, estimated_soc=estimator.soc,
                         polarization_v=state.polarization_v, voltage_v=measured_voltage,
                         measured_current_a=measured_current, previous_applied_current_a=previous_current,
                         requested_current_a=requested_current_a, interval_current_a=applied,
                         state=bms.state, reason=bms.reason))
        if k < steps:
            state = advance(profile.battery, state, applied, profile.dt_s)
            previous_current = applied
    charge_as = math.fsum(row['interval_current_a'] * profile.dt_s for row in rows[:-1])
    summary = dict(profile=asdict(profile), fault=asdict(fault), requested_current_a=requested_current_a,
                   intervals=steps, samples=len(rows), final_true_soc=state.soc,
                   final_estimated_soc=estimator.soc, estimator_error=estimator.soc - state.soc,
                   applied_charge_as=charge_as, trip_time_s=trip_time,
                   final_bms_state=bms.state, fault_reason=bms.reason)
    return rows, summary
