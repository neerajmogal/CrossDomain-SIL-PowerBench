"""Preparation contracts only: never load C code or launch a compiler."""
import copy,ctypes,math,unittest
from pathlib import Path
from unittest.mock import patch
from powerbench.sil.compiled_bms import ABI,Input,Output,State,Oracle,frame,vectors,expected,compare,make_input,MUTATIONS,validate_manifest
from powerbench.sil.directional import build_cases,reference

class CompiledPreparationTests(unittest.TestCase):
    def test_typed_oracle_matches_every_original_observation(self):
        prepared={c['id']:c for c in vectors()}
        for case in build_cases():
            old=reference(case);new=expected(prepared[case['id']])
            for a,b in zip(old,new):
                self.assertEqual(a[1:10],b['memory'],case['id'])
                self.assertEqual(a[10:16],[b['output'][k] for k in ('charge','discharge','command_a','state','reason','reset_accepted')],case['id'])
    def test_layout_expectations_are_python_only_until_native_build(self):
        self.assertEqual((ctypes.sizeof(Input),ctypes.sizeof(Output),ctypes.sizeof(State)),(40,16,16))
        self.assertEqual((ABI[8],ABI[13]),(32,12))
    def test_types_quality_and_sequence_fail_closed(self):
        base=[60.,0.,.6,0.,0,0]
        for change in (dict(voltage_v=True),dict(quality=0),dict(tick=99),dict(schema=2),dict(reset=2)):
            o=Oracle()
            for j in range(3):o.step(frame(base,j))
            bad=frame(base,3);bad.update(change);r=o.step(bad)
            self.assertEqual((r['output']['reason'],r['output']['command_a']),(1,0.))
    def test_uint32_wrap_and_independent_instances(self):
        a=Oracle();b=Oracle();a.next_tick=0xffffffff;a.started=1
        r=a.step(frame([60.,0.,.6,0.,0,0],0xffffffff));self.assertEqual(r['next_tick'],0)
        self.assertEqual(b.next_tick,0);self.assertEqual(b.controller.memory,[0]*9)
        self.assertEqual(a.step(frame([60.,0.,.6,0.,0,0],0))['next_tick'],1)
    def test_corrupted_output_or_state_is_rejected(self):
        good=expected(vectors()[0]);self.assertTrue(compare(good,good))
        for kind in ('permission','time','state','nan'):
            bad=copy.deepcopy(good)
            if kind=='permission':bad[-1]['output']['charge']=1-bad[-1]['output']['charge']
            elif kind=='time':bad[-1]['next_tick']+=1
            elif kind=='state':bad[-1]['memory'][3]=7
            else:bad[-1]['output']['command_a']=math.nan
            self.assertFalse(compare(bad,good))
    def test_finite_large_value_is_not_legacy_nan_token(self):
        u=make_input(frame([60.,0.,.6,1e300,0,0],0));self.assertTrue(math.isfinite(u.request_a));self.assertEqual(u.quality,31)
    def test_future_mutation_selectors_are_unique_not_executed_mutants(self):
        source=(Path(__file__).resolve().parents[1]/'controller/bms_supervisor.c').read_text()
        for old,new in MUTATIONS.values():self.assertEqual(source.count(old),1);self.assertNotEqual(old,new)
    def test_old_arithmetic_probe_cannot_be_loaded_as_controller(self):
        root=Path(__file__).resolve().parents[1]
        probe = '{"status": "PASS", "kind": "arithmetic_probe"}'
        with patch.object(Path, "read_text", return_value=probe):
            with self.assertRaisesRegex(ValueError, "No permitted completed controller build"):
                validate_manifest(root / "results/probe/report.json", root)

    def test_incomplete_or_wrong_shape_build_manifest_is_rejected(self):
        root = Path(__file__).resolve().parents[1]
        fields = '"status":"BUILT","kind":"powerbench_bms_controller","compiler_family":"gcc"'
        sources = '"controller/bms_supervisor.c":"sample","interfaces/bms_supervisor_v1.h":"sample"'
        cases = (
            ('[]', "Build manifest must be a JSON object"),
            ('{' + fields + ',"sources":null}', "Missing controller source/header provenance"),
            ('{' + fields + ',"sources":{' + sources + '}}',
             "Missing or invalid binary filename/hash"),
            ('{' + fields + ',"sources":{' + sources + '},"library":7,"library_sha256":"sample"}',
             "Missing or invalid binary filename/hash"),
        )
        for manifest, diagnostic in cases:
            with self.subTest(diagnostic=diagnostic, manifest=manifest):
                with patch.object(Path, "read_text", return_value=manifest):
                    with self.assertRaisesRegex(ValueError, diagnostic):
                        validate_manifest(root / "results/local_native/build.json", root)
