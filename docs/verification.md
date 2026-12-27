# Verification and known outcomes

## Fresh candidate verification

The source ZIP was extracted into a fresh validation directory and run with
CPython 3.14.6 in isolated mode on Windows x64. The Python commands were
invoked from outside the extract and used the standard library. The included
data-independent package reproduces the synthetic experiments; experimental
replay requires the external measurements and separate tooling.

| Check | Result |
| --- | --- |
| Included unit and regression methods | 44 passed, zero failures/errors/skips. The earlier candidate passed 43 methods after replacing a private fixture. The extra method checks malformed native build manifests. |
| Python-only quick start | Both synthetic application profiles ran, with 6,001 samples each and final SOC approximately 0.5950 and 0.6025. Responsive and frozen driver examples ran 10,001 trace rows each with 16 scenario checks each. JSON, full CSV and the SVG were generated. |
| Frozen oracle | Python matched the 65 saved cases with 653 observations. This checks current Python results against the frozen expected decisions and states. |
| Fresh native source build | The documented GCC C17 recipe built the DLL from the extracted C/header files, created its manifest and passed the ABI checks. All 65 cases and 653 observations matched. Eight direct Python/C comparisons on four oversized fields, each with and without shutdown, agreed on output and state. |
| Earlier prebuilt native replay | An earlier detached run loaded the hash-matched historical DLL and passed the same 65 cases and 653 observations. The package distributes neither build. |
| Synthetic MIL inputs | Generated 56 directional stimulus cases under a relative output directory. Licensed-engine execution belongs to the historical study. |
| Error handling | Missing frozen vectors and an absent native manifest returned actionable errors. Malformed native manifests and an already existing demo directory returned controlled failures. |

The unit tests and direct comparisons are overlapping checks of the same
engineering policies. Counts describe their own scopes.
[Curated machine-readable results](../evidence/verification-summary.json)

### Candidate changes

The direct Python BMS previously raised `OverflowError` on integers outside
binary64 representability. It now applies the existing invalid-input
transition. A shutdown still takes priority. Valid inputs preserve the
established contract, including saturation to ±15 A for large finite requests.
The compiled host adapter already mapped oversized values to invalid frames.

A synthetic manifest now verifies the same arithmetic-probe rejection as
the test that formerly read a private results file. The optional CLI now
rejects malformed or incomplete build manifest objects before attempting
native execution. The C source bytes are unchanged. Older MATLAB, Simulink
and Simscape Electrical evidence applies to its recorded source versions.
Their engine-specific artifacts are outside this source package.

## Reused engineering evidence

- The recorded full private Python software campaign passed 141 methods
  with no failures/errors/skips. The detached campaign covers the 44 included
  methods.
- Historical base MATLAB: 12 battery cases and 157 checks. Saved directional
  MIL: 56 cases, with compared timed decisions and ideal actuation. Historical
  native electrical simulation resolved PWM, passive decay and the
  phase-sensitive turn-off current. During the study, a broad shutdown
  comparison failed and a later scoped phase-aware check passed. These
  statements have distinct scopes.
- The earlier GCC host campaign included 31 matched closed-loop cases over
  430,031 rows and six executable negative variants rejected. Detection of
  selected mutations does not imply exhaustive code or numerical coverage.
- Historical numerical checks included timestep refinement and an
  independent RK4 comparison within prescribed tolerances. The finite
  7 A perturbation study passed its matrix. The 8 A screening failed in
  40 of 44 cases, including 10 violations of the sampled 8.5 A ceiling.
  These outcomes are scoped to their original modeled conditions.

## Expected failure and outstanding qualification

The modeled responsive driver turns off after a delay. In the frozen-device
case the diagnostic is correctly asserted while current continues. This is
a verification pass for fault observation with a simulated interruption
failure. The separate ideal battery isolation calculation retains 474.438 J
at 30 ms, with a connected-source equilibrium of 460.8 J.

The sealed independent Samsung UDDS voltage prediction failed at 54.496 mV
time-weighted RMSE and 238.601 mV peak against limits of 30 mV and 150 mV.
Later internal assessments and the bounded family study did not qualify a
model. Oxford capacity transfer is a separate characterization result.
The evidence establishes neither physical protection nor ECU scheduling,
device ratings or functional-safety compliance.

To reproduce the runnable work, use [the quick start](../README.md) and
compare the new summary to the scoped record. See [optional tools](optional-tools.md)
for typed native and licensed model routes.

## Check the downloaded files

From the root of a clean extract in PowerShell, compare the payload to the
[SHA-256 manifest](../SHA256SUMS). The manifest lists the hashed paths and
excludes itself.

```powershell
@'
from hashlib import sha256
from pathlib import Path

manifest = Path("SHA256SUMS")
entries = [line.split("  ", 1) for line in manifest.read_text(encoding="ascii").splitlines()]
expected = {name for _, name in entries}
actual = {file.as_posix() for file in Path(".").rglob("*") if file.is_file()}
if len(expected) != len(entries) or actual != expected | {manifest.name}:
    raise SystemExit("Package file list differs from SHA256SUMS")
for digest, name in entries:
    if sha256(Path(name).read_bytes()).hexdigest() != digest:
        raise SystemExit(f"SHA-256 mismatch: {name}")
print(f"Verified {len(entries)} payload hashes")
'@ | python -I -B -
```

Run this before generating local outputs. A Git checkout also has Git's
metadata directory, so use the source archive or compare the committed
paths separately.
