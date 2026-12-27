"""Finite DC-link voltage/current cascade and predetermined scenario checks."""

from dataclasses import asdict, replace
import math

from powerbench.control.bms import Bms
from powerbench.control.bus import BusSupervisor, gate_ports
from powerbench.control.current import CurrentController
from powerbench.control.estimator import SocEstimator
from powerbench.control.voltage import VoltageController
from powerbench.control.ports import PortActuator, IsolationMonitor
from powerbench.plant.battery import BatteryState, terminal_voltage
from powerbench.plant.dclink import DcLinkParameters, advance_dclink
from powerbench.validation import positive
from powerbench.sil.actuation import ACTUATOR_CASES, envelope_stop_reason, evaluate_actuation
from powerbench.sil.conditions import SensitivityCondition

CASES = ('load', 'load_step', 'source', 'reversal', 'overcurrent')
SUPERVISED_CASES = ('deficit_recovery', 'excess_recovery', 'undervoltage',
                    'overvoltage', 'bus_sensor_invalid')
ALL_CASES = CASES + SUPERVISED_CASES + tuple(ACTUATOR_CASES)


def requested_ports(scenario, time_s):
    resistance = 48.0 if scenario == 'load_step' and time_s >= 1.5 else 96.0
    source = 3.0 if scenario == 'source' or (scenario == 'reversal' and time_s >= 1.5) else 0.0
    if time_s >= 1.0:
        if scenario == 'undervoltage' or (scenario == 'deficit_recovery' and time_s < 1.15):
            source = -7.0
        elif scenario == 'overvoltage' or (scenario == 'excess_recovery' and time_s < 1.15):
            source = 9.0
        elif scenario in ACTUATOR_CASES:
            source = -7.0 if scenario.endswith('undervoltage') else 9.0
    return resistance, source


def simulate_dclink(profile, scenario, dt_s=0.0002, experiment=None):
    if scenario not in ALL_CASES:
        raise ValueError('unknown DC-link scenario')
    positive('dt_s', dt_s)
    if experiment is not None:
        if not isinstance(experiment, SensitivityCondition):
            raise ValueError('experiment must be a validated SensitivityCondition')
        if scenario not in ('deficit_recovery', 'overvoltage') or dt_s > 0.0002:
            raise ValueError('sensitivity uses deficit_recovery/overvoltage and dt <=0.0002 s')
    if scenario in ACTUATOR_CASES and dt_s > 0.0002:
        raise ValueError('actuator-fault cases require dt <=0.0002 s')
    ratio = 4.0 / dt_s
    if not math.isfinite(ratio) or ratio > 100_000:
        raise ValueError('DC-link dt must divide 4 s and use <=100000 steps')
    steps = round(ratio)
    if not math.isclose(steps * dt_s, 4.0, rel_tol=0, abs_tol=1e-12):
        raise ValueError('DC-link dt must divide 4 s and use <=100000 steps')
    for event_s in (1.0, 1.01, 1.5):
        if not math.isclose(round(event_s / dt_s) * dt_s, event_s, rel_tol=0, abs_tol=1e-12):
            raise ValueError('DC-link events must lie on sample grid')
    if scenario in SUPERVISED_CASES and not math.isclose(round(1.15 / dt_s) * dt_s, 1.15, rel_tol=0, abs_tol=1e-12):
        raise ValueError('DC-link pulse end must lie on sample grid')
    parameters = DcLinkParameters()
    inner, outer = CurrentController(), VoltageController()
    controller_path_r = parameters.resistance_ohm
    if experiment is not None:
        profile = replace(profile, battery=replace(profile.battery, r0_ohm=profile.battery.r0_ohm * experiment.resistance_scale))
        parameters = replace(parameters, inductance_h=parameters.inductance_h * experiment.l_scale,
                             capacitance_f=parameters.capacitance_f * experiment.c_scale,
                             resistance_ohm=parameters.resistance_ohm * experiment.resistance_scale)
        inner.max_reference_a = outer.max_reference_a = experiment.reference_limit_a
    battery = BatteryState(profile.initial_soc, profile.initial_polarization_v)
    estimator = SocEstimator(profile.battery.capacity_ah, profile.initial_estimated_soc)
    bms = Bms(profile.limits)
    supervisor = BusSupervisor() if scenario in SUPERVISED_CASES or scenario in ACTUATOR_CASES else None
    actuator = PortActuator(ACTUATOR_CASES[scenario]) if scenario in ACTUATOR_CASES else None
    monitor = IsolationMonitor() if actuator else None
    current, bus = 0.0, 96.0
    previous_mean = previous_bias = 0.0
    rows, intervals = [], []
    trip = None
    bus_trip = bus_trip_voltage = None
    isolation_achieved = None
    experiment_status, termination_reason = 'COMPLETED_HORIZON', ''
    for k in range(steps + 1):
        time = k * dt_s
        resistance, requested_source = requested_ports(scenario, time)
        current_error, bus_error = experiment.errors(time) if experiment else (0.0, 0.0)
        if experiment:
            resistance *= experiment.load_scale
        bias = 20.0 if scenario == 'overcurrent' and 1.0 <= time < 1.01 else 0.0
        bias += current_error
        measured_a = current + bias
        measured_bus_v = None if scenario == 'bus_sensor_invalid' and 1.0 <= time < 1.01 else bus + bus_error
        bus_measurement_valid = (isinstance(measured_bus_v, (int, float)) and
                                 not isinstance(measured_bus_v, bool) and math.isfinite(measured_bus_v))
        measured_battery_v = terminal_voltage(profile.battery, battery, current)
        if k:
            try:
                estimator.update(previous_mean + previous_bias, dt_s)
            except ValueError:
                bms.trip('estimator_domain_error')
        bms.update(measured_a, measured_battery_v, estimator.soc)
        if not bms.enabled and trip is None:
            trip = time
        if supervisor:
            supervisor.update(measured_bus_v)
            if not supervisor.permitted and bus_trip is None:
                bus_trip, bus_trip_voltage = time, measured_bus_v if bus_measurement_valid else None
        permitted = bms.enabled and (supervisor is None or supervisor.permitted)
        if permitted:
            reference = outer.command(measured_bus_v, dt_s)
            duty, reference = inner.command(reference, measured_a, measured_battery_v,
                                            measured_bus_v, controller_path_r, dt_s)
        else:
            # Never substitute plant truth for an invalid controller measurement.
            outer.reset()
            inner.reset()
            duty = reference = 0.0
        actuator_data = None
        if actuator:
            actuator_data = actuator.apply(time, 1 / resistance, requested_source, not permitted)
            conductance, source = actuator_data['applied_conductance_s'], actuator_data['applied_source_a']
            isolated = actuator_data['load_isolated_feedback'] and actuator_data['source_isolated_feedback']
            monitor.update(time, actuator_data['isolation_commanded'], actuator_data['load_isolated_feedback'],
                           actuator_data['source_isolated_feedback'])
            if isolated and isolation_achieved is None:
                isolation_achieved = time
        else:
            conductance, source = (gate_ports(1 / resistance, requested_source, permitted)
                                   if supervisor else (1 / resistance, requested_source))
            isolated = supervisor is not None and not permitted
        row = dict(time_s=time, current_a=current, true_bus_v=bus, measured_bus_v=measured_bus_v,
                   measured_current_a=measured_a, battery_voltage_v=measured_battery_v,
                   true_soc=battery.soc, estimated_soc=estimator.soc, reference_a=reference,
                   active_duty=duty if permitted else None, switching_enabled=permitted,
                   state=bms.state, reason=bms.reason, voltage_integral_a=outer.integral_a,
                   current_integral_v=inner.integral_v,
                   load_resistance_ohm=1 / conductance if conductance else None,
                   load_conductance_s=conductance, requested_load_resistance_ohm=resistance,
                   requested_external_source_a=requested_source,
                   ports_isolated=isolated,
                   bus_supervisor_state=supervisor.state if supervisor else 'NOT_MODELLED',
                   bus_supervisor_reason=supervisor.reason if supervisor else '',
                   bus_measurement_valid=bus_measurement_valid,
                   external_source_a=source, current_bias_a=bias, interval_mean_current_a=None,
                   current_sensor_error_a=bias, bus_sensor_error_v=bus_error,
                   effective_duty=None, conduction_s=None)
        if actuator:
            row.update(actuator_data, internal_source_v=terminal_voltage(profile.battery, battery, 0),
                       isolation_diagnostic_state=monitor.state, isolation_diagnostic_reason=monitor.reason)
        rows.append(row)
        if actuator:
            termination_reason = envelope_stop_reason(bus)
            if termination_reason:
                experiment_status = 'STOPPED_ENVELOPE'
                break
        if k < steps:
            battery, current, bus, energy = advance_dclink(parameters, profile.battery, battery,
                                                          current, bus, duty, conductance,
                                                          source, dt_s, permitted)
            previous_mean, previous_bias = energy['mean_current_a'], bias
            intervals.append(energy)
            row.update(interval_mean_current_a=previous_mean,
                       **{key: value for key, value in energy.items() if key != 'mean_current_a'})
    # Give the terminal row the same CSV columns, with no nonexistent next step.
    for key in rows[0]:
        rows[-1].setdefault(key, None)
    sums = {key: math.fsum(m[key] for m in intervals)
            for key in intervals[0] if key.endswith('_j') or key == 'charge_as'}
    summary = dict(profile=asdict(profile), dclink=asdict(parameters),
                   voltage_controller=dict(target_v=outer.target_v, kp=outer.kp, ki=outer.ki,
                                           max_reference_a=outer.max_reference_a),
                   current_controller=dict(kp=inner.kp, ki=inner.ki, duty_min=inner.duty_min,
                                           duty_max=inner.duty_max, max_reference_a=inner.max_reference_a,
                                           feedforward_path_r_ohm=controller_path_r),
                   sensitivity=asdict(experiment) if experiment else None,
                   scenario=scenario, dt_s=dt_s, duration_s=rows[-1]['time_s'], planned_duration_s=4.0,
                   experiment_status=experiment_status, termination_reason=termination_reason, samples=len(rows),
                   final_true_soc=battery.soc, final_estimated_soc=estimator.soc,
                   estimator_error=estimator.soc - battery.soc, final_current_a=current,
                   final_bus_v=bus, minimum_bus_v=min(r['true_bus_v'] for r in rows),
                   maximum_bus_v=max(r['true_bus_v'] for r in rows),
                   peak_current_a=max(abs(r['current_a']) for r in rows),
                   trip_time_s=trip, final_bms_state=bms.state, fault_reason=bms.reason,
                   bus_supervision=asdict(supervisor.limits) if supervisor else None,
                   bus_trip_time_s=bus_trip, bus_trip_voltage_v=bus_trip_voltage,
                   final_bus_supervisor_state=supervisor.state if supervisor else 'NOT_MODELLED',
                   bus_fault_reason=supervisor.reason if supervisor else '',
                   final_requested_source_a=rows[-1]['requested_external_source_a'],
                   final_applied_source_a=rows[-1]['external_source_a'],
                   final_applied_conductance_s=rows[-1]['load_conductance_s'],
                   final_ports_isolated=rows[-1]['ports_isolated'],
                   port_actuator=asdict(actuator.parameters) if actuator else None,
                   isolation_request_time_s=actuator.first_request_s if actuator else None,
                   isolation_achieved_time_s=isolation_achieved,
                   isolation_diagnostic_state=monitor.state if monitor else 'NOT_MODELLED',
                   isolation_diagnostic_reason=monitor.reason if monitor else '',
                   isolation_diagnostic_time_s=monitor.fault_time_s if monitor else None,
                   absolute_step_residual_sum_j=math.fsum(abs(m['energy_residual_j']) for m in intervals), **sums)
    return rows, summary


def evaluate_dclink_accounting(profile, scenario, rows, summary):
    if scenario not in ALL_CASES:
        raise ValueError('unknown DC-link scenario')
    checks = []

    def condition(name, passed, observed, expected):
        checks.append(dict(check=name, status='PASS' if passed else 'FAIL', observed=observed, expected=expected))

    def close(name, actual, expected, tolerance):
        valid = isinstance(actual, (float, int)) and math.isfinite(actual) and abs(actual - expected) <= tolerance
        checks.append(dict(check=name, status='PASS' if valid else 'FAIL', observed=actual,
                           expected=expected, absolute_tolerance=tolerance))

    dt = summary['dt_s']
    for key in ('energy_residual_j', 'bus_energy_residual_j', 'absolute_step_residual_sum_j'):
        close(key, summary[key], 0, 1e-7)
    for key in ('path_loss_j', 'battery_internal_loss_j', 'load_energy_j'):
        condition(key + '_nonnegative', summary[key] >= 0, summary[key], '>=0 J')
    charge = math.fsum(r['interval_mean_current_a'] * dt for r in rows[:-1])
    close('charge_budget_as', summary['charge_as'], charge, 1e-10)
    close('soc_charge_accounting', summary['final_true_soc'], profile.initial_soc - charge / (3600 * profile.battery.capacity_ah), 1e-10)
    bias_charge = math.fsum(r['current_bias_a'] * dt for r in rows[:-1])
    expected_error = profile.initial_estimated_soc - profile.initial_soc - bias_charge / (3600 * profile.battery.capacity_ah)
    close('estimator_bias_accounting', summary['estimator_error'], expected_error, 1e-10)
    delta_c = 0.5 * summary['dclink']['capacitance_f'] * (rows[-1]['true_bus_v']**2 - rows[0]['true_bus_v']**2)
    close('capacitor_endpoint_energy_j', summary['capacitor_energy_change_j'], delta_c, 1e-8)
    close('bus_port_energy_j', summary['bus_energy_j'] + summary['source_energy_j'] - summary['load_energy_j'], delta_c, 1e-7)
    for key in ('energy_residual_j', 'capacitor_energy_change_j', 'bus_energy_j', 'source_energy_j', 'load_energy_j'):
        close('logged_' + key, math.fsum(r[key] for r in rows[:-1]), summary[key], 1e-8)
    expected_end = summary['duration_s'] if scenario in ACTUATOR_CASES else 4.0
    close('sample_count', len(rows), round(expected_end / dt) + 1, 0)
    close('final_sample_s', rows[-1]['time_s'], expected_end, 1e-12)
    close('logged_final_soc', rows[-1]['true_soc'], summary['final_true_soc'], 1e-12)
    close('logged_final_voltage_v', rows[-1]['true_bus_v'], summary['final_bus_v'], 1e-12)
    condition('terminal_no_future_step', all(rows[-1][key] is None for key in
              ('interval_mean_current_a', 'energy_residual_j', 'capacitor_energy_change_j')),
              'terminal interval fields', 'None')
    numeric = ('current_a', 'true_bus_v', 'measured_current_a', 'battery_voltage_v',
               'true_soc', 'estimated_soc', 'reference_a', 'voltage_integral_a', 'current_integral_v')
    finite_bus_samples = all((r['measured_bus_v'] is None and scenario == 'bus_sensor_invalid'
                              and r['bus_measurement_valid'] is False)
                             or (isinstance(r['measured_bus_v'], (int, float)) and math.isfinite(r['measured_bus_v']))
                             for r in rows)
    condition('finite_samples', all(math.isfinite(r[key]) for r in rows for key in numeric) and finite_bus_samples,
              'sampled numeric states; declared missing bus measurements use null', 'finite numeric values')
    condition('reference_bounds', all(abs(r['reference_a']) <= 8 for r in rows), 'battery-current request', 'within +/-8 A')
    condition('active_duty_bounds', all(0.05 <= r['active_duty'] <= 0.95 for r in rows if r['switching_enabled']), 'active duty', '[0.05,0.95]')
    return checks


def evaluate_dclink(profile, scenario, rows, summary):
    checks = evaluate_dclink_accounting(profile, scenario, rows, summary)

    def condition(name, passed, observed, expected):
        checks.append(dict(check=name, status='PASS' if passed else 'FAIL', observed=observed, expected=expected))

    def close(name, actual, expected, tolerance):
        valid = isinstance(actual, (float, int)) and math.isfinite(actual) and abs(actual - expected) <= tolerance
        checks.append(dict(check=name, status='PASS' if valid else 'FAIL', observed=actual,
                           expected=expected, absolute_tolerance=tolerance))

    dt = summary['dt_s']
    if scenario in ACTUATOR_CASES:
        evaluate_actuation(scenario, rows, summary, condition, close)
    elif scenario in SUPERVISED_CASES:
        evaluate_supervision(scenario, rows, summary, condition, close)
    elif scenario == 'overcurrent':
        close('trip_time_s', summary['trip_time_s'], 1.0, dt)
        after = [r for r in rows if r['time_s'] >= 1.0]
        condition('latched_disabled', all(not r['switching_enabled'] and r['state'] == 'FAULT' for r in after), 'post-fault samples', 'FAULT; switching disabled')
        condition('controller_reset', all(r['voltage_integral_a'] == 0 and r['current_integral_v'] == 0 and r['reference_a'] == 0 for r in after), 'post-fault controller states', 'both reset; request zero')
        condition('current_not_erased_at_trip', abs(after[0]['current_a']) > 1, after[0]['current_a'], '|i| >1 A')
        isolated = [r for r in rows if r['time_s'] >= 1.01]
        close('passive_current_decay_a', max(abs(r['current_a']) for r in isolated), 0, 1e-9)
        rc_error = max(abs(r['true_bus_v'] - isolated[0]['true_bus_v'] * math.exp(-(r['time_s'] - isolated[0]['time_s']) / 9.6)) for r in isolated)
        close('post_trip_rc_decay_error_v', rc_error, 0, 1e-6)
        condition('bus_droops_after_trip', summary['final_bus_v'] < 90, summary['final_bus_v'], '<90 V; voltage regulation unavailable')
        condition('overcurrent_reason', summary['fault_reason'] == 'overcurrent', summary['fault_reason'], 'overcurrent')
    else:
        settled = [r for r in rows if r['time_s'] >= 1.5 and not (scenario in ('load_step', 'reversal') and r['time_s'] < 3.0)]
        close('settled_voltage_error_v', max(abs(r['true_bus_v'] - 96) for r in settled), 0, 0.25)
        close('settled_current_error_a', max(abs(r['current_a'] - r['reference_a']) for r in settled), 0, 0.05)
        condition('voltage_envelope', all(90 <= r['true_bus_v'] <= 102 for r in rows),
                  [summary['minimum_bus_v'], summary['maximum_bus_v']], '[90,102] V')
        condition('peak_current_bound', summary['peak_current_a'] <= 8, summary['peak_current_a'], '<=8 A')
        condition('no_trip', summary['trip_time_s'] is None and all(r['state'] == 'ENABLED' for r in rows), summary['final_bms_state'], 'ENABLED throughout')
        sign = -1 if scenario in ('source', 'reversal') else 1
        late_mean = math.fsum(r['current_a'] for r in rows if r['time_s'] >= 3.5) / sum(r['time_s'] >= 3.5 for r in rows)
        condition('late_power_direction', sign * late_mean > 0, late_mean, 'negative charges battery; positive discharges')
    return checks


def evaluate_supervision(scenario, rows, summary, condition, close):
    """Fixed supervisory expectations, independent of the runtime supervisor."""
    dt = summary['dt_s']

    def valid(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    condition('bus_limits', summary['bus_supervision'] == dict(minimum_v=84.0, maximum_v=108.0),
              summary['bus_supervision'], 'inclusive [84,108] V')
    condition('measurement_flags_consistent', all(r['bus_measurement_valid'] is valid(r['measured_bus_v']) for r in rows),
              'validity flag versus measurement', 'consistent')
    condition('combined_permission', all(r['switching_enabled'] ==
              (r['state'] == 'ENABLED' and r['bus_supervisor_state'] == 'PERMITTED') for r in rows),
              'switching permission', 'BMS AND bus supervisor')
    condition('bms_independent', summary['trip_time_s'] is None and all(r['state'] == 'ENABLED' for r in rows),
              summary['final_bms_state'], 'BMS ENABLED throughout')
    condition('supervised_current_bound', summary['peak_current_a'] <= 8.5, summary['peak_current_a'], '<=8.5 A')
    condition('supervised_voltage_envelope', all(83.9 <= r['true_bus_v'] <= 108.1 for r in rows),
              [summary['minimum_bus_v'], summary['maximum_bus_v']], '[83.9,108.1] V')
    expected_source = -7.0 if scenario in ('deficit_recovery', 'undervoltage') else 9.0 if scenario in ('excess_recovery', 'overvoltage') else 0.0
    requested_ok = all(r['requested_load_resistance_ohm'] == 96.0 and
                       r['requested_external_source_a'] == (expected_source if r['time_s'] >= 1.0 and
                       (scenario in ('undervoltage', 'overvoltage') or r['time_s'] < 1.15) else 0.0) for r in rows)
    condition('requested_port_waveform', requested_ok, 'requested ports', 'documented resistor/current pulse or sustained step')
    ports_ok = all((r['ports_isolated'] is (not r['switching_enabled'])) and
                   r['load_conductance_s'] == (1 / 96 if r['switching_enabled'] else 0.0) and
                   r['load_resistance_ohm'] == (96.0 if r['switching_enabled'] else None) and
                   r['external_source_a'] == (r['requested_external_source_a'] if r['switching_enabled'] else 0.0)
                   for r in rows)
    condition('port_commands_match_permission', ports_ok, 'applied ports versus request/permission', 'isolated on inhibit; requested ports otherwise')
    expected_validity = all(r['bus_measurement_valid'] is not
                            (scenario == 'bus_sensor_invalid' and 1.0 <= r['time_s'] < 1.01) for r in rows)
    condition('measurement_fault_waveform', expected_validity, 'measurement validity versus time', 'missing only for declared sensor fault')
    if scenario in ('deficit_recovery', 'excess_recovery'):
        condition('no_supervisor_trip', summary['bus_trip_time_s'] is None and
                  all(r['bus_supervisor_state'] == 'PERMITTED' for r in rows), summary['final_bus_supervisor_state'], 'PERMITTED throughout')
        condition('recovery_voltage_window', all(84 <= r['true_bus_v'] <= 108 for r in rows),
                  [summary['minimum_bus_v'], summary['maximum_bus_v']], '[84,108] V')
        late = [r for r in rows if r['time_s'] >= 3.0]
        close('recovered_voltage_error_v', max(abs(r['true_bus_v'] - 96) for r in late), 0, 0.25)
        close('recovered_current_error_a', max(abs(r['current_a'] - r['reference_a']) for r in late), 0, 0.05)
        late_mean = math.fsum(r['current_a'] for r in rows if r['time_s'] >= 3.5) / sum(r['time_s'] >= 3.5 for r in rows)
        condition('recovered_discharge_direction', late_mean > 0, late_mean, '>0 A; battery supplies baseline resistor')
        return

    expected_reason = {'undervoltage': 'bus_undervoltage', 'overvoltage': 'bus_overvoltage',
                       'bus_sensor_invalid': 'invalid_bus_measurement'}[scenario]
    condition('bus_fault_reason', summary['bus_fault_reason'] == expected_reason, summary['bus_fault_reason'], expected_reason)
    trip = summary['bus_trip_time_s']
    bad = [r for r in rows if not valid(r['measured_bus_v']) or not 84 <= r['measured_bus_v'] <= 108]
    first_bad = bad[0]['time_s'] if bad else None
    condition('bus_trip_within_one_sample', trip is not None and first_bad is not None and
              0 <= trip - first_bad <= dt + 1e-12, [trip, first_bad], 'trip on first invalid sample; <=one dt')
    condition('bus_trip_before_deadline', trip is not None and 1.0 <= trip <= 2.0, trip, '[1,2] s')
    if scenario == 'bus_sensor_invalid':
        close('invalid_measurement_trip_time_s', trip, 1.0, dt)
        condition('invalid_sensor_control_inhibited', all(not r['switching_enabled'] and r['measured_bus_v'] is None
                  for r in rows if not r['bus_measurement_valid']), 'missing samples', 'null and switching disabled')
    else:
        sign = 1 if scenario == 'undervoltage' else -1
        condition('reference_saturated_before_trip', trip is not None and
                  any(sign * r['reference_a'] == 8.0 for r in rows if r['time_s'] < trip),
                  'pre-trip reference', 'signed 8 A limit reached')
        expected_voltage = 84.0 if scenario == 'undervoltage' else 108.0
        close('sampled_trip_threshold_v', summary['bus_trip_voltage_v'], expected_voltage, 0.1)
    after = [r for r in rows if trip is not None and r['time_s'] >= trip]
    condition('bus_fault_latched', bool(after) and all(r['bus_supervisor_state'] == 'FAULT' and
              r['bus_supervisor_reason'] == expected_reason and not r['switching_enabled'] for r in after),
              'post-trip bus state', 'FAULT; original reason; switching disabled')
    condition('supervisor_controller_reset', bool(after) and all(r['voltage_integral_a'] == 0 and
              r['current_integral_v'] == 0 and r['reference_a'] == 0 and r['active_duty'] is None for r in after),
              'post-trip controller state', 'reset; reference zero; no active duty')
    condition('post_trip_ports_isolated', bool(after) and all(r['ports_isolated'] and
              r['load_conductance_s'] == 0 and r['external_source_a'] == 0 for r in after),
              'post-trip applied ports', 'G=Is=0')
    condition('supervisor_current_not_erased', bool(after) and abs(after[0]['current_a']) > 1,
              after[0]['current_a'] if after else None, '|current at trip| >1 A')
    isolated = [r for r in rows if trip is not None and r['time_s'] >= trip + 0.01 - 1e-12]
    close('supervisor_passive_decay_a', max(abs(r['current_a']) for r in isolated) if isolated else None, 0, 1e-9)
    drift = max(abs(r['true_bus_v'] - isolated[0]['true_bus_v']) for r in isolated) if isolated else None
    close('isolated_capacitor_voltage_drift_v', drift, 0, 1e-8)
