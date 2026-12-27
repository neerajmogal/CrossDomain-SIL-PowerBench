"""Policy contracts independent of the MATLAB implementation or report counts."""
import math
import unittest
from powerbench.control.directional import DirectionalBms

class DirectionalTests(unittest.TestCase):
    def ready(self):
        b=DirectionalBms()
        self.assertEqual([b.update(60,0,.6,0)['state'] for _ in range(3)],[0,0,1])
        return b

    def test_directional_limits_and_neutral_hysteresis_release(self):
        for voltage,soc,state,chg,dis,permitted,forbidden in (
                (69,.6,2,0,1,5,-5),(44,.6,3,1,0,-5,5),(60,.91,2,0,1,5,-5),(60,.09,3,1,0,-5,5)):
            with self.subTest(voltage=voltage,soc=soc):
                b=self.ready();r=b.update(voltage,0,soc,permitted)
                self.assertEqual((r['state'],r['charge'],r['discharge'],r['command_a']),(state,chg,dis,permitted))
                self.assertEqual(b.update(voltage,0,soc,forbidden)['command_a'],0)
                self.assertEqual(b.update(60,0,.6,5)['state'],state)
                self.assertEqual([b.update(60,0,.6,0)['state'] for _ in range(3)],[5,5,1])

    def test_overcurrent_mitigation_debounce_and_signed_priority(self):
        for current,reason in ((16,2),(-16,3)):
            b=self.ready();a=b.update(60,current,.6,5);c=b.update(60,current,.6,5)
            self.assertEqual((a['state'],a['command_a']),(6,0))
            self.assertEqual((c['state'],c['reason']),(4,reason))
            self.assertEqual(b.update(60,math.nan,.6,0)['reason'],reason)
        b=self.ready();b.update(60,16,.6,0)
        self.assertEqual([b.update(60,0,.6,0)['state'] for _ in range(4)],[5,5,5,1])

    def test_reset_edge_qualification_and_post_reset_dwell(self):
        b=self.ready();b.update(60,math.nan,.6,0)
        self.assertFalse(b.update(60,0,.6,0,True)['reset_accepted'])
        for _ in range(8):self.assertEqual(b.update(60,0,.6,0,True)['state'],4)
        b.update(60,0,.6,0,False)
        accepted=b.update(60,0,.6,0,True)
        self.assertEqual((accepted['state'],accepted['reset_accepted']),(5,1))
        self.assertEqual([b.update(60,0,.6,0)['state'] for _ in range(3)],[5,5,1])

    def test_invalid_shutdown_conflict_and_recovery_interruption(self):
        for value in (math.nan,math.inf,-math.inf,True,None):
            b=self.ready();r=b.update(value,0,.6,5)
            self.assertEqual((r['state'],r['reason'],r['command_a']),(4,1,0))
        b=self.ready();self.assertEqual(b.update(69,0,.09,0)['reason'],4)
        b=self.ready();self.assertEqual(b.update(73,0,.6,0)['reason'],6)
        b=self.ready();self.assertEqual(b.update(60,0,.6,0,False,True)['state'],6)
        self.assertEqual(b.update(60,0,.6,0)['state'],4)
        b=self.ready();b.update(69,0,.6,0);b.update(60,0,.6,0)
        self.assertEqual(b.update(69,0,.6,0)['state'],5)
        self.assertEqual([b.update(60,0,.6,0)['state'] for _ in range(3)],[5,5,1])

    def test_exact_boundaries_and_request_clamp(self):
        for voltage,soc in ((44.8,.6),(68.8,.6),(60,.1),(60,.9)):
            b=self.ready();self.assertEqual(b.update(voltage,0,soc,5)['state'],1)
        for voltage,state in ((math.nextafter(44.8,-math.inf),3),(math.nextafter(68.8,math.inf),2)):
            b=self.ready();self.assertEqual(b.update(voltage,0,.6,0)['state'],state)
        b=self.ready();self.assertEqual(b.update(60,15,.6,100)['command_a'],15)
        self.assertEqual(b.update(60,-15,.6,-100)['command_a'],-15)

    def test_startup_directional_flags_clear_after_qualified_initialization(self):
        for voltage,request in ((69,-5),(44,5)):
            b=DirectionalBms();self.assertEqual(b.update(voltage,0,.6,0)['state'],0)
            self.assertEqual([b.update(60,0,.6,0)['state'] for _ in range(3)],[0,0,1])
            r=b.update(60,0,.6,request)
            self.assertEqual((r['state'],r['command_a']),(1,request))
