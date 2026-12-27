# Optional tools and model paths

## Python and packages

The tested standalone environment is Windows x64 with Python 3.14.6. The
Python quick start uses only the standard library. No package install is
needed. Use an existing suitable interpreter or the official installation
guidance. Existing C binaries and commercial modeling products are excluded
from this source package. [Python on Windows](https://docs.python.org/3.14/using/windows.html)

## Historical MATLAB, Simulink and Simscape Electrical workflows

The historical experiments used R2026b Update 3. Base MATLAB independently
checked the battery equations. A Simulink directional MIL experiment used
a MATLAB Function block and Unit Delay at 10 ms. The historical Simscape
Electrical experiment used a conserving network and explicit switch/diode
paths. This source package preserves their aggregate results. The engine
scripts, models and binaries are outside the distributed scope, so their
execution cannot be reproduced from the public package alone.

The Python generator reproduces the 56 synthetic directional stimuli used
for model interoperability. It writes JSON and requires only Python:

```powershell
python -I -B run.py mil-input build/mil
```

The generated JSON is sufficient for inspecting input trajectories. The
historical engine runs and their outputs are described in the
[verification record](verification.md#reused-engineering-evidence).
[MATLAB Function block documentation](https://www.mathworks.com/help/simulink/slref/matlabfunction.html)

## Optional compiled C vectors on Windows x64

The historical and detached builds used GCC 16.2.0 targeting
`x86_64-w64-mingw32` and C17.
The portable source uses the C standard library and a binary64, typed
in-process ABI. Other toolchain/ABI combinations are unverified. Use an
existing appropriately licensed GCC. The source package supplies no compiler.

From the package root, in a session where the intended GCC is available.
If you use an explicit compiler path, set `$gcc` to that path instead.
Use a fresh `results/local_native` directory for this recipe.

```powershell
$gcc = (Get-Command gcc -CommandType Application -ErrorAction Stop).Source
& $gcc --version
& $gcc -dumpmachine
if (Test-Path -LiteralPath 'results/local_native') { throw "Use a fresh package or build directory" }
New-Item -ItemType Directory -Path 'results/local_native' -ErrorAction Stop | Out-Null
& $gcc -std=c17 -m64 -O0 -Wall -Wextra -Wpedantic -Werror -fno-fast-math -ffp-contract=off -fno-common -shared -DPB_BUILD_DLL '-Wl,--dynamicbase,--nxcompat' controller/bms_supervisor.c -o results/local_native/powerbench_bms.dll -lm
if ($LASTEXITCODE -ne 0) { throw "Native build failed" }
@'
import hashlib, json
from pathlib import Path
out = Path("results/local_native")
dll = out / "powerbench_bms.dll"
paths = ("controller/bms_supervisor.c", "interfaces/bms_supervisor_v1.h")
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
manifest = {
    "status": "BUILT",
    "kind": "powerbench_bms_controller",
    "compiler_family": "gcc",
    "library": dll.name,
    "library_sha256": sha(dll),
    "sources": {path: sha(path) for path in paths},
}
(out / "build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
'@ | python -I -B -
if ($LASTEXITCODE -ne 0) { throw "Manifest creation failed" }
python -I -B run.py native results/local_native/build.json
```

Use these commands only on a library built locally from trusted source.
Loading a DLL executes native code. Manifest hashes identify file bytes.
Build provenance comes from using the trusted compiler and source. The loader
checks the source and DLL hashes, then queries the loaded library's ABI
before replay. The detached ZIP replay produced 65 cases and 653 matching
observations. The pre-existing historical DLL and the fresh local DLL are
both excluded from the source package. [w64devkit release](https://github.com/skeeto/w64devkit/releases/tag/v2.12.1)
