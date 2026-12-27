import copy
import unittest
from powerbench.sil.directional import build_cases,reference,evaluate

class DirectionalEvidenceTests(unittest.TestCase):
    def test_all_hand_contracts_and_invariants(self):
        cases=build_cases();self.assertEqual(len(cases),len({c['id'] for c in cases}))
        for case in cases:
            with self.subTest(case=case['id']):self.assertTrue(all(evaluate(case,reference(case),reference(case)).values()))

    def test_gate_rejects_corrupted_state_permission_reset_and_command(self):
        case=build_cases()[0];expected=reference(case)
        for column,value in ((10,0),(13,4),(14,99),(15,1),(16,100)):
            bad=copy.deepcopy(expected);bad[3][column]=value
            self.assertFalse(all(evaluate(case,bad,expected).values()))
        self.assertFalse(all(evaluate(case,expected[:-1],expected).values()))
