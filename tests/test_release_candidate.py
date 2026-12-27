import json
import unittest
from pathlib import Path

from powerbench.control.directional import DirectionalBms
from powerbench.sil.compiled_bms import compare, expected


ROOT = Path(__file__).resolve().parents[1]


def started_supervisor():
    supervisor = DirectionalBms()
    for _ in range(3):
        supervisor.update(60.0, 0.0, 0.6, 0.0)
    return supervisor


class ReleaseCandidateTests(unittest.TestCase):
    def test_oversize_integer_in_each_input_denies_both_directions(self):
        for field in range(4):
            with self.subTest(field=field):
                inputs = [60.0, 0.0, 0.6, 3.0]
                inputs[field] = 10**400
                supervisor = started_supervisor()
                result = supervisor.update(*inputs)
                self.assertEqual(
                    result,
                    dict(charge=0, discharge=0, command_a=0.0, state=4, reason=1, reset_accepted=0),
                )
                self.assertEqual(supervisor.memory[3], 1)

    def test_shutdown_priority_on_oversize_input(self):
        supervisor = started_supervisor()
        result = supervisor.update(60.0, -(10**400), 0.6, -3.0, shutdown=True)
        self.assertEqual(
            result,
            dict(charge=0, discharge=0, command_a=0.0, state=6, reason=7, reset_accepted=0),
        )
        self.assertEqual(supervisor.memory[3], 7)

    def test_large_finite_integer_requests_still_saturate(self):
        for requested, accepted in ((10**300, 15.0), (-(10**300), -15.0)):
            with self.subTest(requested=accepted):
                result = started_supervisor().update(60.0, 0.0, 0.6, requested)
                self.assertEqual(result["state"], 1)
                self.assertEqual(result["reason"], 0)
                self.assertEqual(result["command_a"], accepted)

    def test_frozen_oracle_agreement(self):
        frozen = json.loads((ROOT / "evidence/frozen_vectors.json").read_text(encoding="utf-8"))
        self.assertEqual((len(frozen), sum(len(row["case"]["frames"]) for row in frozen)), (65, 653))
        for row in frozen:
            with self.subTest(case=row["case"]["id"]):
                self.assertTrue(compare(expected(row["case"]), row["expected"]))
