# System architecture and equations

```mermaid
flowchart LR
    B["Synthetic battery: SOC and RC voltage"] --- L["Inductor and averaged half bridge"] --- V["DC-link capacitor, source and load"]
    B -. measured terminal voltage and current .-> S["Sensor packet"]
    V -. measured bus voltage .-> S
    S --> E["Measured-current SOC estimate"]
    E --> C["10 ms directional supervisor: Python or host C"]
    S --> C
    C --> P["Permissions, fast interlocks and request slew"]
    S --> P
    P --> I["0.2 ms current PI"]
    I --> D["Modeled driver: target, actual and feedback"]
    D -. applied duty and enable .-> L
    D -. feedback and diagnostic .-> P
```

Connections between the battery, half bridge and bus depict simulated
electrical power flow. The sensor and command paths transfer signals.
The main Python example is averaged. The licensed native Simscape assessment
used a different conserving network, explicit switch/diode paths and a
5 kHz carrier. Secondary isolation evidence comes from another idealized
experiment. These systems have separate solver and validation boundaries.

## Mathematical model

Let battery current `I` in A be positive on discharge. SOC `z` is a fraction,
`Q` is capacity in Ah, `vp` is polarization voltage in V, and time is in s.
In the one-RC model:

```text
z_next = z - I*dt/(3600*Q)
tau    = Rp*Cp
vp_next = Rp*I + (vp - Rp*I)*exp(-dt/tau)
U      = Ns*(3 + 1.2*z)
Vterm  = U - I*R0 - vp
```

The OCV equation is invented for the synthetic pack. The RC step assumes held
current with fixed coefficients. The estimator integrates accepted measured
charge. Sensor bias can produce persistent SOC error.

For the averaged half-bridge, upper-rail duty is `d`, `L` is inductance,
`C` is bus capacitance, `RL` is winding resistance, `Is` is source current,
and `G` is load conductance:

```text
L*di/dt    = (U - vp) - (R0 + RL)*i - d*Vbus
C*dVbus/dt = d*i + Is - G*Vbus
E_L = L*i^2/2
E_C = C*Vbus^2/2
```

The directional loop's inner PI subtracts the proportional and integral
voltage corrections from fixed 59.52 V feedforward, applies active duty bounds
0.05–0.95, and freezes integration when saturation would worsen. Its
reference cap is 7 A. The supervisor's separate command cap is 15 A.
The cascade in the separate bus regulation experiment generates current
reference from an outer voltage PI.

The seven BMS states are INIT, NORMAL, CHARGE_INHIBITED, DISCHARGE_INHIBITED,
FAULT_LATCHED, RECOVERY and SAFE_SHUTDOWN. Nine state fields retain startup
count, inhibit flags, reason, overcurrent count, neutral count, recovery
count, previous reset and previous state. At every 50th directional current
step, the BMS uses measured voltage/current and estimated SOC. Its decisions
are held between supervisory hits. Invalid/stale and bus interlocks operate on
the fast path. Gate target, actual enable and battery current are distinct.

[Battery implementation](../src/powerbench/plant/battery.py) ·
[Directional transition](../src/powerbench/control/directional.py) ·
[Closed-loop path](../src/powerbench/sil/closed_loop.py) ·
[C frame and state](../interfaces/bms_supervisor_v1.h)
