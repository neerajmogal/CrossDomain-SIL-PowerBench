# CrossDomain-SIL-PowerBench

Research Prototype 0.9 studies how a battery supervisor and bidirectional
DC-DC converter respond when measurements, commands and driver behavior
disagree. A synthetic one-RC battery model and coulomb-counting estimator
feed a seven-state BMS with separate charge and discharge permissions.
An averaged half-bridge model exercises converter control and fault response.

The [offline Python reference](#quick-start) includes the plant, controller
and fault scenarios. A [C17 build on Windows x64](docs/optional-tools.md)
reproduces the 10 ms supervisory SIL checks. Detached verification passed
44 Python tests, and the fresh C build matched 65 cases and 653 observations.
The frozen-driver scenario detected the fault while current continued to flow.

This release documents earlier MATLAB, Simulink and Simscape Electrical
verification. The experimental research reports Oxford battery
characterization and a failed independent Samsung voltage prediction.
The evidence covers simulation and host execution. Hardware behavior and
ECU timing require separate verification. **Version 1.0 remains unaccepted.**

```mermaid
flowchart LR
    P["Battery, half bridge and DC link"] --> S["Sampled voltage and current"]
    S --> E["Coulomb-counting SOC estimate"]
    E --> B["10 ms directional BMS"]
    S --> B
    S --> G["Fast interlocks and 0.2 ms current PI"]
    B --> G
    G --> D["Driver target, actual enable and feedback"]
    D --> P
    D --> G
```

## Quick start

Use 64-bit CPython 3.14.6 on Windows to reproduce the tested environment.
Other versions and operating systems have no release verification. The Python demo and
included tests use only the standard library. From this package's root, for
example in PowerShell:

```powershell
python --version
python -I -B run.py test
python -I -B run.py demo --out build/demo
```

Use a new output directory on subsequent runs. The demo generates a JSON
summary, full synthetic trace CSVs and an SVG comparing two shutdown scenarios.
The same commands run without a MATLAB installation, a C compiler, raw datasets
or internet access. The Python demo compares the Python oracle against saved
synthetic vectors. [Optional C build and historical licensed-engine scope](docs/optional-tools.md)

## Engineering objective and architecture

The project connects a battery and finite DC link to a signed current
controller. The battery has an equivalent circuit, a charge state and a
polarization state. The sensor path feeds a coulomb-counting estimate and the
directional finite-state supervisor. The controller and modeled driver then
produce the effective duty and gate state for the simulated power stage.

| Component | Implemented scope |
| --- | --- |
| Battery and estimation | 16-series automotive and stationary synthetic profiles, discharge-positive current, series resistance and one RC polarization branch with an exponential held-current update. Measured current integrates separately from plant truth. |
| Directional BMS | Seven states, nine memory fields, independent charge/discharge permissions, threshold hysteresis, persistence, first-fault latch, startup and qualified recovery. Supervisory period is 10 ms. |
| Converter and control | Averaged half bridge with a 10 mH inductor and 0.10 F bus. The directional closed-loop current PI uses a 0.2 ms step, bounded duty and conditional integration. The separately assessed native network resolves 5 kHz switching. |
| Fault model | Measurement disturbances, fast gate checks, driver delay, frozen enable and passive current decay. A separate simulation studies ideal secondary interruption. |
| Model and software verification | Python reference and C17 supervisor tested on Windows x64, with historical MATLAB, Simulink and Simscape studies. C covers the 10 ms supervisor. The plant, estimator, PI and actuator run in Python in host SIL. |

[Signal flow, equations and timing](docs/architecture.md) ·
[Directional requirements](docs/directional_requirements.csv) ·
[Closed-loop requirements](docs/closed_loop_requirements.csv)

## Main results

| Evidence | Recorded result |
| --- | --- |
| Detached source package | 44 Python methods passed. The Python oracle and fresh GCC build each matched the same 65 frozen cases and 653 observations. Eight additional paired edge checks agreed. |
| Historical engineering campaign | 141 private software methods passed. The earlier compiled supervisor matched 31 closed-loop cases across 430,031 rows. Six intentionally incorrect compiled variants were rejected. |
| Responsive shutdown | Target drops at 0.5000 s, actual enable drops at 0.5020 s and sampled current reaches zero at 0.5028 s. |
| Frozen driver | A diagnostic appears at 0.5050 s with actual enable still active and simulated battery current about +2.999403 A. Interruption fails in the injected case. |
| Secondary isolation | The simulated battery path opens. At the separate study endpoint the DC link still contains 474.438 J. A connected source can sustain 460.8 J at equilibrium. |
| Oxford measured-cell comparison | Cell 2 own-capacity shape: 13.725 mV time-weighted RMSE / 118.137 mV peak. Cell 1 capacity transferred to Cell 2: 15.799 mV / 176.215 mV. |
| Sealed Samsung UDDS | 54.496 mV time-weighted RMSE / 238.601 mV peak. Both exceed the predeclared 30 mV / 150 mV limits. |

![Synthetic shutdown and frozen-driver current](docs/figures/fault_trace.svg)

[Verification and known failed outcomes](docs/verification.md) ·
[Dataset attribution, acquisition and research references](docs/data-and-references.md)

## Verification matrix

| Requirement | Implementation | Evidence scope |
| --- | --- | --- |
| DIR-001 to DIR-004: startup, directional permissions, immediate inhibit, qualified reset | [Python state transition](src/powerbench/control/directional.py), [C supervisor](controller/bms_supervisor.c) | Fresh directional tests and frozen-vector replay |
| DIR-005 to DIR-006: agreement and evidence integrity | [Typed host interface](src/powerbench/sil/compiled_bms.py), [evidence tests](tests/test_directional_evidence.py) | Fresh Python/C comparison and corruption checks. MATLAB/Simulink agreement and model reopening are historical. |
| CL-001 to CL-006: tracking, fault response, charge and energy budgets | [Closed-loop harness](src/powerbench/sil/closed_loop.py), [DC-link integration](src/powerbench/plant/dclink.py) | Fresh scoped Python closed-loop tests and the two demo faults. The full qualification campaign is historical. |
| CL-007 to CL-008: model agreement, solver refinement and evidence rejection | [Closed-loop harness](src/powerbench/sil/closed_loop.py), [historical scope](docs/verification.md#reused-engineering-evidence) | Historical independent-engine agreement, refinement and closed-loop log mutations. |

## Repository navigation

| Path | Contents |
| --- | --- |
| `src/powerbench/plant`, `src/powerbench/control` | Original synthetic equations and controller components |
| `src/powerbench/sil`, `configs` | Modeled experiment harnesses and two synthetic profiles |
| `controller`, `interfaces` | Portable C17 source and typed host interface |
| `tests`, `evidence/frozen_vectors.json` | Runnable public tests and synthetic frozen frames and outputs |
| `docs` | Architecture, optional dependencies, requirements and evidence scope |
| `SHA256SUMS` | SHA-256 for each distributed payload |

## Limits and future research

The tests address simulated behavior and host execution. Physical pack
accuracy, ECU deadlines, component ratings, real interruption, standards
compliance and HIL are outside the demonstrated scope. The failed
experimental identification is retained. Future work would need traceable
measurement uncertainty, better low-SOC and current/history coverage, and a
fresh independently reserved evaluation after qualification. A separate
hardware study would need device, driver and residual-energy evidence.

The project used substantial AI assistance for implementation, testing,
analysis and documentation. [MIT licence](LICENSE) · [Contribution and licence scope](docs/licensing.md) ·
[Third-party notices](THIRD_PARTY_NOTICES.md) · [Draft release notes](RELEASE_NOTES.md)
