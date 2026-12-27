"""Foreground commands for the source-only PowerBench release candidate."""

import argparse
import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from powerbench.sil import closed_loop, directional, simulation
from powerbench.sil.compiled_bms import Library, compare, expected


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def frozen_vectors():
    path = ROOT / "evidence/frozen_vectors.json"
    if not path.is_file():
        raise ValueError("Missing evidence/frozen_vectors.json. Restore it from the complete candidate package.")
    return json.loads(path.read_text(encoding="utf-8"))


def verify_vectors(library=None):
    cases = frozen_vectors()
    observations = 0
    for record in cases:
        case = record["case"]
        if library is None:
            actual = expected(case)
        else:
            controller = library.controller()
            actual = [controller.step_frame(frame) for frame in case["frames"]]
        if not compare(actual, record["expected"]):
            raise ValueError(f"Frozen-vector mismatch in {case['id']}.")
        observations += len(actual)
    return {"cases": len(cases), "observations": observations}


def write_fault_plot(path, traces):
    colors = {"shutdown": "#11647b", "stuck_enabled": "#b94735"}
    current = closed_loop.INDEX["current"]
    plot = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 360" role="img">',
        '<title>Simulated loaded shutdown and frozen driver</title>',
        '<rect width="780" height="360" fill="white"/>',
        '<text x="54" y="28" font-size="17">Simulated loaded shutdown and frozen driver</text>',
        '<path d="M 65 55 V 289 H 745" stroke="#344154" fill="none"/>',
        '<path d="M 235 55 V 289" stroke="#a0aab5" stroke-dasharray="4 4"/>',
        '<text x="245" y="92" font-size="12">Shutdown target at 0.500 s</text>',
        '<text x="390" y="340" font-size="13" text-anchor="middle">Time [s]</text>',
        '<text x="-174" y="20" transform="rotate(-90)" font-size="13">Battery current [A]</text>',
    ]
    for time in (0.0, 0.5, 1.0, 1.5, 2.0):
        plot.append(f'<text x="{65 + 340 * time:g}" y="309" text-anchor="middle">{time:.1f}</text>')
    for amps in range(4):
        plot.append(f'<text x="56" y="{289 - 65 * amps + 4:g}" text-anchor="end">{amps}</text>')
    for name, items in traces.items():
        points = " ".join(f"{65 + 340 * row[0]:.2f},{289 - 65 * row[current]:.2f}" for row in items)
        plot.append(f'<polyline points="{points}" fill="none" stroke="{colors[name]}" stroke-width="2"/>')
    plot.extend([
        '<text x="460" y="183" fill="#11647b">Responsive shutdown</text>',
        '<text x="460" y="205" fill="#b94735">Frozen driver</text>',
        '</svg>',
    ])
    path.write_text("\n".join(plot), encoding="utf-8")


def demo(output):
    report = {"mode": "Fresh Python simulation", "profiles": {}, "closed_loop": {}}
    report["python_oracle_against_frozen_vectors"] = verify_vectors()
    for name, request in (("automotive", 3.0), ("stationary", -3.0)):
        _, summary = simulation.simulate(simulation.load_profile(name), request)
        report["profiles"][name] = {
            key: summary[key] for key in
            ("requested_current_a", "samples", "final_true_soc", "final_estimated_soc", "final_bms_state")
        }
    traces = {}
    for case in closed_loop.scenarios():
        name = case["id"]
        if name in ("shutdown", "stuck_enabled"):
            traces[name] = closed_loop.simulate(case)
            checks, metrics = closed_loop.evaluate(case, traces[name])
            if not all(checks.values()):
                raise ValueError(f"Scenario checks failed in {name}.")
            report["closed_loop"][name] = {"samples": len(traces[name]), "checks": checks, "metrics": metrics}
    if output:
        output.mkdir(parents=True)
        write_json(output / "summary.json", report)
        for name, rows in traces.items():
            with (output / f"{name}.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(closed_loop.COLUMNS)
                writer.writerows(rows)
        write_fault_plot(output / "fault_trace.svg", traces)
    print(json.dumps(report, indent=2, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    draw = commands.add_parser("demo", help="Run Python-only profiles, frozen oracle and closed-loop checks.")
    draw.add_argument("--out", type=Path, help="New directory for JSON, CSV and SVG files.")
    commands.add_parser("test", help="Run the included dependency-free tests.")
    mil = commands.add_parser("mil-input", help="Generate synthetic inputs for optional Simulink MIL.")
    mil.add_argument("out", type=Path, help="New directory for input.json and subsequent MIL outputs.")
    native = commands.add_parser("native", help="Replay frozen vectors with a locally built C controller.")
    native.add_argument("manifest", type=Path, help="Trusted build manifest under the package results/ directory.")
    args = parser.parse_args()
    try:
        if args.command == "demo":
            demo(args.out)
        elif args.command == "test":
            suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
            return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1
        elif args.command == "mil-input":
            cases = [{"id": case["id"], "inputs": case["inputs"]} for case in directional.build_cases()]
            args.out.mkdir(parents=True)
            write_json(args.out / "input.json", {"cases": cases})
            print(f"Wrote {len(cases)} synthetic cases for optional Simulink MIL.")
        else:
            if not args.manifest.is_file():
                raise ValueError("Native build manifest is missing. See docs/optional-tools.md or use demo.")
            report = verify_vectors(Library(args.manifest, ROOT))
            print(json.dumps({"mode": "Host-compiled C vectors", **report}, indent=2))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"PowerBench: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
