"""Declared actuator-fault cases and independent numerical acceptance checks."""

import math
from powerbench.control.ports import PortActuatorParameters
from powerbench.validation import finite

ACTUATOR_CASES = {
    'delay_undervoltage': PortActuatorParameters(delay_s=0.020),
    'delay_overvoltage': PortActuatorParameters(delay_s=0.020),
    'stuck_load_undervoltage': PortActuatorParameters(stuck_load=True),
    'stuck_source_overvoltage': PortActuatorParameters(stuck_source=True),
    'stuck_both_undervoltage': PortActuatorParameters(stuck_load=True, stuck_source=True),
    'stuck_both_overvoltage': PortActuatorParameters(stuck_load=True, stuck_source=True),
}

ENVELOPE_MIN_V = 75.0
ENVELOPE_MAX_V = 120.0


def envelope_stop_reason(bus_v):
    finite('bus_v', bus_v)
    if bus_v < ENVELOPE_MIN_V:
        return 'experiment_bus_low'
    if bus_v > ENVELOPE_MAX_V:
        return 'experiment_bus_high'
    return ''


def evaluate_actuation(scenario, rows, summary, condition, close):
    dt = summary['dt_s']
    delay = scenario.startswith('delay_')
    low = scenario.endswith('undervoltage')
    stuck_load = scenario.startswith(('stuck_load_', 'stuck_both_'))
    stuck_source = scenario.startswith(('stuck_source_', 'stuck_both_'))
    expected_source = -7.0 if low else 9.0
    trip = summary['bus_trip_time_s']
    condition('actuator_bus_trip_window', trip is not None and 1 <= trip <= 2, trip, '[1,2] s')
    expected_bus_reason = 'bus_undervoltage' if low else 'bus_overvoltage'
    condition('actuator_bus_reason', summary['bus_fault_reason'] == expected_bus_reason,
              summary['bus_fault_reason'], expected_bus_reason)
    violations = [r for r in rows if not 84 <= r['measured_bus_v'] <= 108]
    first_bad = violations[0]['time_s'] if violations else None
    condition('actuator_trip_latency', trip is not None and first_bad is not None and
              0 <= trip - first_bad <= dt + 1e-12, [trip, first_bad], '<=one dt after first sampled violation')
    condition('actuator_bms_independent', summary['trip_time_s'] is None and all(r['state'] == 'ENABLED' for r in rows),
              summary['final_bms_state'], 'BMS ENABLED throughout')
    condition('actuator_combined_permission', all(r['switching_enabled'] ==
              (r['state'] == 'ENABLED' and r['bus_supervisor_state'] == 'PERMITTED') for r in rows),
              'switching permission', 'BMS AND bus supervisor')
    condition('actuator_current_bound', summary['peak_current_a'] <= 8.5, summary['peak_current_a'], '<=8.5 A')
    condition('actuator_requested_ports', all(r['requested_load_resistance_ohm'] == 96 and
              r['requested_external_source_a'] == (expected_source if r['time_s'] >= 1 else 0) for r in rows),
              'requested ports', '96 ohm and declared persistent signed current step')
    close('actuator_request_time_s', summary['isolation_request_time_s'], trip if trip is not None else -1, dt)
    condition('actuator_sample_grid', all(abs(r['time_s'] - k * dt) <= 1e-12 for k, r in enumerate(rows)),
              'saved sample times', 'consecutive dt grid from zero')
    condition('actuator_command_latched', all(r['isolation_commanded'] is
              (trip is not None and r['time_s'] >= trip) for r in rows), 'isolation command', 'true from trip onward')
    for field, predicate in (
            ('isolation_request_time_s', lambda r: r['isolation_commanded']),
            ('isolation_achieved_time_s', lambda r: r['ports_isolated']),
            ('isolation_diagnostic_time_s', lambda r: r['isolation_diagnostic_state'] == 'FAULT')):
        observed = next((r['time_s'] for r in rows if predicate(r)), None)
        recorded = summary[field]
        consistent = recorded is None if observed is None else isinstance(recorded, (float, int)) and abs(recorded - observed) <= 1e-12
        condition('logged_' + field, consistent, recorded, observed)
    condition('logged_final_diagnostic', summary['isolation_diagnostic_state'] == rows[-1]['isolation_diagnostic_state'] and
              summary['isolation_diagnostic_reason'] == rows[-1]['isolation_diagnostic_reason'],
              'summary versus final diagnostic sample', 'same state and reason')

    # Position and applied-port expectations derive from the documented mode,
    # not from the injected parameter dictionary or diagnostic output.
    feedback_ok = ports_ok = True
    for r in rows:
        # A sampled delay may finish one dt after its continuous deadline.
        before = trip is None or r['time_s'] < trip + (0.020 if delay else 0.0)
        after = trip is not None and r['time_s'] >= trip + (0.020 if delay else 0.0) + dt + 1e-12
        for field, stuck in (('load_isolated_feedback', stuck_load), ('source_isolated_feedback', stuck_source)):
            if stuck or before:
                feedback_ok &= r[field] is False
            elif after or not delay:
                feedback_ok &= r[field] is True
        ports_ok &= (r['load_conductance_s'] == (0 if r['load_isolated_feedback'] else 1 / 96) and
                     r['external_source_a'] == (0 if r['source_isolated_feedback'] else r['requested_external_source_a']) and
                     r['ports_isolated'] is (r['load_isolated_feedback'] and r['source_isolated_feedback']))
    condition('actuator_position_feedback', bool(feedback_ok), 'observed port positions', 'documented independent channel behaviour')
    condition('actuator_applied_ports', bool(ports_ok), 'applied conductance/current', 'match positions, not isolation command alone')
    after_trip = [r for r in rows if trip is not None and r['time_s'] >= trip]
    condition('actuator_fault_latched', bool(after_trip) and all(r['bus_supervisor_state'] == 'FAULT' and
              not r['switching_enabled'] for r in after_trip), 'post-trip bus permission', 'latched inhibit')
    condition('actuator_controllers_reset', bool(after_trip) and all(r['reference_a'] == 0 and
              r['voltage_integral_a'] == 0 and r['current_integral_v'] == 0 for r in after_trip),
              'post-trip PI states', 'zero')
    condition('actuator_current_not_erased', bool(after_trip) and abs(after_trip[0]['current_a']) > 1,
              after_trip[0]['current_a'] if after_trip else None, '|i at trip| >1 A')
    decayed = [r for r in rows if trip is not None and r['time_s'] >= trip + 0.01 - 1e-12]
    close('actuator_passive_decay_a', max(abs(r['current_a']) for r in decayed) if decayed else None, 0, 1e-9)
    close('actuator_planned_horizon_s', summary['planned_duration_s'], 4, 0)
    close('actuator_actual_duration_s', summary['duration_s'], rows[-1]['time_s'], 1e-12)
    condition('native_model_domain_retained', all(0 < r['internal_source_v'] < r['true_bus_v'] for r in rows),
              'all saved states', '0<E<Vbus; no native-domain exception hidden')
    condition('monitor_precommand_idle', all(r['isolation_diagnostic_state'] == 'IDLE' for r in rows
              if not r['isolation_commanded']), 'pre-command diagnosis', 'IDLE')

    if delay:
        achieved = summary['isolation_achieved_time_s']
        condition('delayed_isolation_timing', trip is not None and achieved is not None and
                  -1e-12 <= achieved - trip - 0.020 <= dt + 1e-12, [trip, achieved], '20 ms delay; <=one dt sampling margin')
        condition('delay_diagnostic_confirmed', summary['isolation_diagnostic_state'] == 'CONFIRMED' and
                  summary['isolation_diagnostic_time_s'] is None and all(r['isolation_diagnostic_state'] != 'FAULT' for r in rows),
                  summary['isolation_diagnostic_state'], 'CONFIRMED without timeout')
        isolated = [r for r in rows if achieved is not None and r['time_s'] >= achieved + 0.01 - 1e-12]
        close('delayed_isolated_voltage_drift_v', max(abs(r['true_bus_v'] - isolated[0]['true_bus_v']) for r in isolated) if isolated else None, 0, 1e-8)
        condition('delay_has_voltage_consequence', any(not 83.9 <= r['true_bus_v'] <= 108.1 for r in rows),
                  [summary['minimum_bus_v'], summary['maximum_bus_v']], 'leaves earlier immediate-isolation envelope')
        condition('delay_completes_horizon', summary['experiment_status'] == 'COMPLETED_HORIZON' and
                  summary['termination_reason'] == '' and abs(summary['duration_s'] - 4) <= 1e-12,
                  summary['experiment_status'], 'COMPLETED_HORIZON at 4 s')
        condition('delay_stays_in_experiment_envelope', all(75 <= r['true_bus_v'] <= 120 for r in rows),
                  [summary['minimum_bus_v'], summary['maximum_bus_v']], '[75,120] V')
        return

    reason = 'both_ports_not_isolated' if stuck_load and stuck_source else 'load_not_isolated' if stuck_load else 'source_not_curtailed'
    condition('isolation_timeout_reason', summary['isolation_diagnostic_reason'] == reason,
              summary['isolation_diagnostic_reason'], reason)
    diagnostic_time = summary['isolation_diagnostic_time_s']
    condition('isolation_timeout_timing', trip is not None and diagnostic_time is not None and
              -1e-12 <= diagnostic_time - trip - 0.030 <= dt + 1e-12,
              [trip, diagnostic_time], '30 ms deadline; <=one dt sampling margin')
    latched = [r for r in rows if diagnostic_time is not None and r['time_s'] >= diagnostic_time]
    condition('isolation_timeout_latched', bool(latched) and all(r['isolation_diagnostic_state'] == 'FAULT' and
              r['isolation_diagnostic_reason'] == reason for r in latched), 'post-timeout diagnosis', 'FAULT; first reason retained')
    condition('stuck_ports_never_falsely_confirm', summary['isolation_achieved_time_s'] is None and
              all(r['isolation_diagnostic_state'] != 'CONFIRMED' for r in rows), 'port confirmation', 'never fully isolated')
    stop_reason = 'experiment_bus_low' if low else 'experiment_bus_high'
    condition('expected_envelope_stop', summary['experiment_status'] == 'STOPPED_ENVELOPE' and
              summary['termination_reason'] == stop_reason and summary['duration_s'] < 4,
              [summary['experiment_status'], summary['termination_reason']], ['STOPPED_ENVELOPE', stop_reason])
    condition('no_earlier_envelope_violation', all(75 <= r['true_bus_v'] <= 120 for r in rows[:-1]),
              'all preceding samples', 'inside experiment envelope')
    final = rows[-1]['true_bus_v']
    condition('sampled_envelope_crossing', 74.95 <= final < 75 if low else 120 < final <= 120.05,
              final, 'first violation; <=0.05 V overshoot; no clipping')
    if scenario == 'stuck_load_undervoltage':
        start = decayed[0] if decayed else None
        error = max(abs(r['true_bus_v'] - start['true_bus_v'] * math.exp(-(r['time_s'] - start['time_s']) / 9.6))
                    for r in decayed) if start else None
        close('stuck_load_rc_reference_error_v', error, 0, 1e-6)
    if scenario == 'stuck_source_overvoltage':
        start = decayed[0] if decayed else None
        error = max(abs(r['true_bus_v'] - start['true_bus_v'] - 90 * (r['time_s'] - start['time_s']))
                    for r in decayed) if start else None
        close('stuck_source_ramp_reference_error_v', error, 0, 1e-7)
