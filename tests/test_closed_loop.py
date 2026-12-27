"""Independent driver contracts and controller anti-windup edge cases."""
import unittest
from powerbench.control.driver import SwitchingDriver
from powerbench.control.current import CurrentController


class ClosedLoopInterfaces(unittest.TestCase):
    def test_driver_holds_pwm_during_disable_delay(self):
        driver=SwitchingDriver()
        self.assertFalse(driver.apply(0.,True,.6,.002)[0])
        self.assertEqual(driver.apply(.002,True,.6,.002)[:2],(True,.6))
        self.assertEqual(driver.apply(.1,False,0.,.002)[:2],(True,.6))
        self.assertEqual(driver.apply(.101,False,0.,.002)[:2],(True,.6))
        self.assertFalse(driver.apply(.102,False,0.,.002)[0])
        self.assertFalse(driver.fault)

    def test_stuck_driver_diagnoses_without_claiming_interruption(self):
        driver=SwitchingDriver();driver.apply(0.,True,.6,0.)
        for t in (.1,.1048):
            actual,duty,feedback,fault=driver.apply(t,False,0.,.002,stuck=True)
            self.assertTrue(actual and feedback);self.assertEqual(duty,.6);self.assertFalse(fault)
        self.assertTrue(driver.apply(.105,False,0.,.002,stuck=True)[3])
        self.assertTrue(driver.actual)
        self.assertTrue(driver.apply(.2,False,0.,.002)[3])  # diagnosis remains latched

    def test_false_feedback_is_independent_of_actual_mode(self):
        driver=SwitchingDriver();driver.apply(0.,True,.6,0.)
        self.assertEqual(driver.apply(.1,True,.6,0.,bad_feedback=True)[::2],(True,False))
        self.assertTrue(driver.apply(.105,True,.6,0.,bad_feedback=True)[3])
        self.assertTrue(driver.actual)

    def test_invalid_driver_inputs_rejected(self):
        for target,duty,delay in ((1,.5,0.),(True,1.1,0.),(True,.5,-1.),(True,float('nan'),0.)):
            with self.assertRaises(ValueError):SwitchingDriver().apply(0.,target,duty,delay)

    def test_pi_clamping_and_downstream_inhibition_reset(self):
        # Isolated interface stress, not a closed-loop physical operating point.
        low=CurrentController(integral_v=100.)
        duty,_=low.command(7.,0.,59.52,96.,.1,.0002)
        self.assertEqual(duty,.05);self.assertEqual(low.integral_v,100.)
        high=CurrentController(integral_v=-100.)
        duty,_=high.command(-7.,0.,59.52,96.,.1,.0002)
        self.assertEqual(duty,.95);self.assertEqual(high.integral_v,-100.)
        high.command(0.,0.,59.52,96.,.1,.0002,enabled=False)
        self.assertEqual(high.integral_v,0.)
