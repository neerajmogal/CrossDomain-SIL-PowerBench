"""Synthetic independent port actuators and command/position timeout diagnosis."""

from dataclasses import dataclass
from powerbench.validation import finite, positive


@dataclass(frozen=True)
class PortActuatorParameters:
    delay_s: float = 0.0
    stuck_load: bool = False
    stuck_source: bool = False

    def __post_init__(self):
        finite('delay_s', self.delay_s)
        if self.delay_s < 0:
            raise ValueError('delay_s must be nonnegative')
        if type(self.stuck_load) is not bool or type(self.stuck_source) is not bool:
            raise ValueError('stuck flags must be boolean')


class PortActuator:
    def __init__(self, parameters=None):
        self.parameters = parameters if parameters is not None else PortActuatorParameters()
        self.first_request_s = None
        self.last_time_s = None

    def apply(self, time_s, requested_conductance_s, requested_source_a, isolate):
        finite('time_s', time_s)
        finite('requested_conductance_s', requested_conductance_s)
        finite('requested_source_a', requested_source_a)
        if time_s < 0 or requested_conductance_s < 0 or type(isolate) is not bool:
            raise ValueError('time/conductance must be nonnegative and isolate boolean')
        if self.last_time_s is not None and time_s < self.last_time_s:
            raise ValueError('actuator time cannot reverse')
        self.last_time_s = time_s
        if isolate and self.first_request_s is None:
            self.first_request_s = time_s
        requested = self.first_request_s is not None
        elapsed = requested and time_s >= self.first_request_s + self.parameters.delay_s
        load_open = bool(elapsed and not self.parameters.stuck_load)
        source_open = bool(elapsed and not self.parameters.stuck_source)

        def state(opened, stuck):
            if opened:
                return 'ISOLATED'
            if requested:
                return 'STUCK_CONNECTED' if stuck else 'DELAYING'
            return 'CONNECTED'

        return dict(isolation_commanded=requested,
                    isolation_request_time_s=self.first_request_s,
                    load_isolated_feedback=load_open, source_isolated_feedback=source_open,
                    actuator_load_state=state(load_open, self.parameters.stuck_load),
                    actuator_source_state=state(source_open, self.parameters.stuck_source),
                    applied_conductance_s=0.0 if load_open else requested_conductance_s,
                    applied_source_a=0.0 if source_open else requested_source_a)


class IsolationMonitor:
    """Consumes only isolation command and position feedback, never fault modes."""

    def __init__(self, timeout_s=0.030):
        self.timeout_s = positive('timeout_s', timeout_s)
        self.state = 'IDLE'
        self.reason = ''
        self.first_request_s = None
        self.fault_time_s = None
        self.last_time_s = None

    def update(self, time_s, isolate_commanded, load_isolated, source_isolated):
        finite('time_s', time_s)
        if time_s < 0 or any(type(v) is not bool for v in (isolate_commanded, load_isolated, source_isolated)):
            raise ValueError('time must be nonnegative and command/feedback boolean')
        if self.last_time_s is not None and time_s < self.last_time_s:
            raise ValueError('monitor time cannot reverse')
        self.last_time_s = time_s
        if self.state == 'FAULT':
            return self.state
        if isolate_commanded and self.first_request_s is None:
            self.first_request_s = time_s
        if self.first_request_s is None:
            return self.state
        if load_isolated and source_isolated:
            if self.state == 'CONFIRMED' or time_s <= self.first_request_s + self.timeout_s:
                self.state = 'CONFIRMED'
            else:
                self.state, self.reason = 'FAULT', 'isolation_confirmation_late'
                self.fault_time_s = time_s
        elif time_s >= self.first_request_s + self.timeout_s:
            self.state = 'FAULT'
            self.fault_time_s = time_s
            self.reason = ('both_ports_not_isolated' if not load_isolated and not source_isolated
                           else 'load_not_isolated' if not load_isolated else 'source_not_curtailed')
        else:
            self.state = 'WAITING'
        return self.state
