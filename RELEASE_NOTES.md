# CrossDomain SIL PowerBench v0.9.1 — Research Prototype

Draft prerelease notes.

This version revises the README and licence notes. The code, tests and
recorded evidence are unchanged from v0.9.0, and the results below come from
the verification of that release.

PowerBench studies how a battery supervisor and bidirectional converter
respond when sensor readings, control requests and driver behavior disagree.
The source package includes a one-RC synthetic battery, coulomb-counting
estimator, directional BMS, averaged half-bridge, current PI and simulated
fault injection. Python runs the core demonstration offline. GCC can build
the C17 supervisor for Windows x64. Previous MATLAB, Simulink and Simscape
Electrical studies provided numerical, directional MIL and switching-network
evidence. This release reports those results in summary form and distributes
the Python/C implementation, synthetic fixtures and project documentation under MIT.

The extracted ZIP passed 44 Python tests. The Python oracle and fresh GCC
build each matched 65 synthetic cases and 653 observations, and eight paired
oversized-input checks agreed. In the loaded Python shutdown, the driver turned
off at 0.5020 s and sampled current reached zero at 0.5028 s. The frozen-driver
case raised a diagnostic at 0.5050 s while battery current remained at
approximately +2.999403 A.
The earlier engineering campaign recorded 141 private software tests, 31
compiled-supervisor closed loops and rejection of six compiled mutants.
The historical MATLAB, Simulink and Simscape campaigns have separate scopes.

The Samsung UDDS voltage prediction failed its 30 mV RMSE and 150 mV peak
limits. The observed errors were 54.496 mV and 238.601 mV. The Oxford
capacity-transfer evaluation gave 15.799 mV RMSE and 176.215 mV peak.
Its capacity-transfer and own-capacity shape results use distinct SOC axes.
Version 1.0 remains unaccepted. A separate ideal isolation model retains DC-link energy.
The simulations establish host and modeled behavior within the tested
conditions. ECU timing, hardware interruption and physical safety require
separate evidence.

Future characterization would require better low-SOC, current and history
coverage and traceable measurement uncertainty, followed by a new independent
evaluation after qualification.

[Quick start](README.md#quick-start) · [Verification](docs/verification.md) ·
[Optional C build](docs/optional-tools.md) · [Experimental references](docs/data-and-references.md)
