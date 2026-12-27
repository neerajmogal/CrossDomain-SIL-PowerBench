"""Battery/BMS/averaged converter integration and fixed numerical acceptance checks."""

from dataclasses import asdict
import math
from powerbench.control.bms import Bms
from powerbench.control.current import CurrentController
from powerbench.control.estimator import SocEstimator
from powerbench.plant.battery import BatteryState, terminal_voltage
from powerbench.plant.converter import ConverterParameters, advance_converter
from powerbench.validation import positive

CASES = ('discharge', 'charge', 'reversal', 'overcurrent')


def simulate_converter(profile, scenario, dt_s=0.0002):
    if scenario not in CASES:
        raise ValueError('unknown converter scenario')
    positive('dt_s', dt_s)
    steps = round(3.0 / dt_s)
    if steps > 100_000 or not math.isclose(steps * dt_s, 3.0, rel_tol=0, abs_tol=1e-12):
        raise ValueError('converter dt must divide 3 s and use <=100000 steps')
    parameters = ConverterParameters()
    controller = CurrentController()
    battery = BatteryState(profile.initial_soc, profile.initial_polarization_v)
    estimator = SocEstimator(profile.battery.capacity_ah, profile.initial_estimated_soc)
    bms = Bms(profile.limits)
    current = 0.0
    previous_mean = previous_bias = 0.0
    rows = []
    metrics = []
    trip = None
    for k in range(steps + 1):
        time = k * dt_s
        reference = -5.0 if scenario == 'charge' or (scenario == 'reversal' and time >= 1.5) else 5.0
        bias = 20.0 if scenario == 'overcurrent' and 1.0 <= time < 1.01 else 0.0
        measured_a = current + bias
        voltage = terminal_voltage(profile.battery, battery, current)
        if k:
            try:
                estimator.update(previous_mean + previous_bias, dt_s)
            except ValueError:
                bms.trip('estimator_domain_error')
        bms.update(measured_a, voltage, estimator.soc)
        if not bms.enabled and trip is None:
            trip = time
        duty, limited_reference = controller.command(reference, measured_a, voltage, parameters.bus_v,
                                                      parameters.resistance_ohm, dt_s, bms.enabled)
        row = dict(time_s=time, current_a=current, measured_current_a=measured_a,
                   reference_a=limited_reference, true_soc=battery.soc, estimated_soc=estimator.soc,
                   voltage_v=voltage, active_duty=duty if bms.enabled else None,
                   switching_enabled=bms.enabled, state=bms.state, reason=bms.reason,
                   interval_mean_current_a=None, effective_duty=None, energy_residual_j=None)
        rows.append(row)
        if k < steps:
            battery, current, energy = advance_converter(parameters, profile.battery, battery, current,
                                                         duty, dt_s, bms.enabled)
            previous_mean, previous_bias = energy['mean_current_a'], bias
            metrics.append(energy)
            row.update(interval_mean_current_a=previous_mean, effective_duty=energy['effective_duty'],
                       energy_residual_j=energy['energy_residual_j'])
    sums = {key: math.fsum(m[key] for m in metrics) for key in metrics[0] if key.endswith('_j') or key == 'charge_as'}
    summary = dict(profile=asdict(profile), converter=asdict(parameters), controller_gains=dict(kp=controller.kp, ki=controller.ki),
                   dt_s=dt_s, duration_s=3.0, scenario=scenario, final_true_soc=battery.soc,
                   final_estimated_soc=estimator.soc, estimator_error=estimator.soc - battery.soc,
                   final_current_a=current, peak_current_a=max(abs(r['current_a']) for r in rows),
                   trip_time_s=trip, final_bms_state=bms.state, fault_reason=bms.reason, **sums)
    return rows, summary


def evaluate_converter(profile, scenario, rows, summary):
    checks = []

    def condition(name, passed, observed, expected):
        checks.append(dict(check=name, status='PASS' if passed else 'FAIL', observed=observed, expected=expected))

    def close(name, actual, expected, tolerance):
        valid = math.isfinite(actual) and abs(actual - expected) <= tolerance
        checks.append(dict(check=name, status='PASS' if valid else 'FAIL', observed=actual,
                           expected=expected, absolute_tolerance=tolerance))

    close('energy_balance_j', summary['energy_residual_j'], 0, 1e-7)
    for key in ('path_loss_j', 'battery_internal_loss_j'):
        condition(key + '_nonnegative', summary[key] >= 0, summary[key], '>=0 J')
    charge = math.fsum(r['interval_mean_current_a'] * summary['dt_s'] for r in rows[:-1])
    close('charge_budget_as', summary['charge_as'], charge, 1e-10)
    close('soc_charge_accounting', summary['final_true_soc'], profile.initial_soc - charge / (3600 * profile.battery.capacity_ah), 1e-10)
    close('logged_final_soc', rows[-1]['true_soc'], summary['final_true_soc'], 1e-12)
    condition('finite_samples', all(math.isfinite(r[k]) for r in rows for k in ('current_a', 'voltage_v', 'true_soc', 'estimated_soc')), 'all numeric states', 'finite')
    active = [r for r in rows if r['switching_enabled']]
    condition('active_duty_bounds', all(0.05 <= r['active_duty'] <= 0.95 for r in active), 'active duty', '[0.05,0.95]')
    if scenario == 'overcurrent':
        close('trip_time_s', summary['trip_time_s'] if summary['trip_time_s'] is not None else -1, 1.0, summary['dt_s'])
        after = [r for r in rows if r['time_s'] >= 1.0]
        condition('latched_disabled', all(not r['switching_enabled'] and r['state'] == 'FAULT' for r in after), 'post-fault samples', 'FAULT; switching disabled')
        condition('current_not_erased_at_trip', abs(after[0]['current_a']) > 1, after[0]['current_a'], '|i| > 1 A')
        settled = max(abs(r['current_a']) for r in rows if r['time_s'] >= 1.01)
        close('passive_current_decay_a', settled, 0, 1e-9)
        condition('overcurrent_reason', summary['fault_reason'] == 'overcurrent', summary['fault_reason'], 'overcurrent')
    else:
        settled = [r for r in rows if r['time_s'] >= 0.5 and not (scenario == 'reversal' and 1.5 <= r['time_s'] < 2.0)]
        tracking = max(abs(r['current_a'] - r['reference_a']) for r in settled)
        close('settled_tracking_error_a', tracking, 0, 0.05)
        condition('peak_current_bound', summary['peak_current_a'] <= 7.0, summary['peak_current_a'], '<=7 A')
        condition('no_trip', summary['trip_time_s'] is None and all(r['state'] == 'ENABLED' for r in rows), summary['final_bms_state'], 'ENABLED without trip')
        if scenario != 'reversal':
            sign = 1 if scenario == 'discharge' else -1
            condition('power_direction', sign * summary['bus_energy_j'] > 0 and sign * charge > 0,
                      summary['bus_energy_j'], 'bus receives energy for discharge; supplies for charge')
    return checks
