"""Separate directional BMS/converter experiment; legacy sources unchanged."""
import math
from powerbench.plant.battery import BatteryParameters, BatteryState, terminal_voltage
from powerbench.plant.dclink import DcLinkParameters, advance_dclink
from powerbench.control.directional import DirectionalBms
from powerbench.control.current import CurrentController
from powerbench.control.bus import BusSupervisor
from powerbench.control.ports import PortActuator
from powerbench.control.driver import SwitchingDriver

INPUTS = 'request voltage_override current_bias soc_override valid delay_s hold reset shutdown driver_delay_s stuck feedback_bad conductance source_disturbance'.split()
COLUMNS = ('time current bus soc vp estimated_soc measured_voltage measured_current measured_bus packet_age '
           'request charge discharge command reference state reason reset_accepted target actual feedback driver_fault '
           'duty integral bus_permitted mean_current charge_as energy_residual bus_residual battery_energy '
           'source_energy load_energy path_loss internal_loss delta_l delta_c accepted_charge saturation valid '
           'stored_l stored_c effective_duty conduction_s').split()
INDEX = {s:i for i,s in enumerate(COLUMNS)}


def scenarios():
    names = ['discharge','charge','reverse','load_step','reference_step','bias','delayed',
             'overvoltage','undervoltage','high_soc','low_soc','discharge_oc','charge_oc',
             'invalid','stale','simultaneous','unsafe_reset','held_reset','repeated',
             'shutdown','slow_driver','stuck_enabled','feedback_failure','bus_excess','request_limit']
    cases = [dict(id=n,kind=n,h=.0002,duration=2.) for n in names]
    for kind in ('reverse','shutdown','discharge'):
        for h in (.0001,.00005):
            cases.append(dict(id=kind+('_half' if h==.0001 else '_quarter'),kind=kind,h=h,duration=2.))
    return cases


def stimulus(c,t):
    # All stimuli are exogenous, not Python plant/supervisor state exports.
    k=c['kind'];request=0. if t<.05 else -3. if k in ('charge','overvoltage','high_soc','charge_oc') else 3.
    v=0.;bias=0.;z=-1.;valid=1;delay=0.;hold=0;reset=0;shutdown=0;driver_delay=.002;stuck=0;fbad=0;g=1/96;dist=0.
    active=.5-1e-12<=t<.7-1e-12
    if k=='reverse' and t>=1-1e-12:request=-3.
    if k=='reference_step':request=0. if t<.05 else 3. if t<.5-1e-12 else 6. if t<1-1e-12 else -6.
    if k=='load_step' and t>=.5-1e-12:g=1/48
    if k=='bias':bias=.05
    if k=='delayed':delay=.0004
    if k=='overvoltage' and active:v=69.
    if k=='undervoltage' and active:v=44.
    if k=='high_soc' and active:z=.91
    if k=='low_soc' and active:z=.09
    if k in ('overvoltage','high_soc') and t>=.6-1e-12:request=3.
    if k in ('undervoltage','low_soc') and t>=.6-1e-12:request=-3.
    if k in ('discharge_oc','unsafe_reset','held_reset','repeated') and .5-1e-12<=t<.55-1e-12:bias=20.
    if k=='charge_oc' and .5-1e-12<=t<.55-1e-12:bias=-20.
    if k=='invalid' and active:valid=0
    if k=='stale' and active:hold=1
    if k=='simultaneous' and active:v=69.;z=.09
    if k in ('unsafe_reset','held_reset','repeated'):
        if .75-1e-12<=t<1.05-1e-12:request=0.
        reset=int(abs(t-.52)<1e-12 or abs(t-.9)<1e-12)
        if k=='held_reset':reset=int(.52-1e-12<=t<1.-1e-12)
        if k=='repeated':
            if 1.3-1e-12<=t<1.35-1e-12:bias=20.
            if 1.55-1e-12<=t<1.85-1e-12:request=0.
            if abs(t-1.7)<1e-12:reset=1
    if k in ('shutdown','slow_driver','stuck_enabled') and t>=.5-1e-12:shutdown=1
    if k=='slow_driver':driver_delay=.004
    if k=='stuck_enabled' and t>=.5-1e-12:stuck=1
    if k=='feedback_failure' and t>=.5-1e-12:fbad=1
    if k=='bus_excess' and .5-1e-12<=t<.7-1e-12:dist=20.
    if k=='request_limit':
        request=0. if t<.05 else 100. if t<.5-1e-12 else -100.
    return [request,v,bias,z,valid,delay,hold,reset,shutdown,driver_delay,stuck,fbad,g,dist]


def simulate(c,integrator=advance_dclink):
    h=c['h'];n=round(c['duration']/h);rate=round(.01/h)
    bp=BatteryParameters(16,10.,.08,.04,500.);p=DcLinkParameters()
    battery=BatteryState(.6);current=0.;bus=96.;estimated=.6
    pi=CurrentController(max_reference_a=7.);bms=DirectionalBms();guard=BusSupervisor()
    driver=SwitchingDriver();ports=PortActuator();reference=0.;feedback=False
    out=dict(charge=0,discharge=0,command_a=0.,state=0,reason=9,reset_accepted=0)
    packets=[];last_packet=None;last_stamp=-1.;mean=0.;previous_bias=0.;accepted=0.;rows=[]
    for step in range(n+1):
        t=step*h
        request,vo,bias,zo,valid,delay,hold,reset,shutdown,dd,stuck,fbad,g,dist=stimulus(c,t)
        true_v=terminal_voltage(bp,battery,current)
        packet=(t,vo if vo>0 else true_v,current+bias,bus+(10. if vo==-1 else 0.),mean+previous_bias,valid)
        packets.append(packet)
        chosen=packets[max(0,step-round(delay/h))]
        if hold and last_packet is not None:chosen=last_packet
        last_packet=chosen
        stamp,mv,mi,mb,mm,ok=chosen;age=t-stamp
        good=bool(ok and age<=.001+1e-12 and all(math.isfinite(x) for x in (mv,mi,mb,mm)))
        if good and stamp>last_stamp:
            if stamp>0:accepted+=mm*h;estimated-=mm*h/36000.
            last_stamp=stamp
        ez=zo if zo>=0 else estimated
        permitted=guard.update(mb if good else float('nan'))
        if step%rate==0:
            out=bms.update(mv if good else float('nan'),mi if good else float('nan'),ez,request,bool(reset),bool(shutdown or driver.fault))
        fast=bool(good and abs(mi)<=15. and permitted and not driver.fault and not shutdown)
        command=out['command_a']
        # Re-evaluate the sign against held permissions, never a fault-injection label.
        sign_ok=(command>0 and out['discharge']) or (command<0 and out['charge'])
        residual_ok=good and not ((mi>.1 and not out['discharge']) or (mi<-.1 and not out['charge']))
        target=bool(fast and sign_ok and residual_ok)
        if target:
            delta=max(-100*h,min(100*h,max(-7.,min(7.,command))-reference))
            reference+=delta
            if not feedback:pi.reset()
            duty,_=pi.command(reference,mi,59.52,mb,.1,h)
            if not feedback:pi.reset()
        else:
            reference=0.;pi.reset();duty=0.
        actual,applied,feedback,driver_fault=driver.apply(t,target,duty,dd,bool(stuck),bool(fbad))
        isolation=ports.apply(t,g,max(-25.,min(25.,1.+96.-bus+dist)),not permitted)
        metrics={key:0. for key in ('mean_current_a','charge_as','energy_residual_j','bus_energy_residual_j',
                 'battery_terminal_energy_j','source_energy_j','load_energy_j','path_loss_j','battery_internal_loss_j',
                 'inductor_energy_change_j','capacitor_energy_change_j','effective_duty','conduction_s')}
        if step<n:
            updated,next_i,next_v,metrics=integrator(p,bp,battery,current,bus,applied,
                isolation['applied_conductance_s'],isolation['applied_source_a'],h,bool(actual))
            if not 75<=next_v<=120 or abs(next_i)>10:
                raise ValueError('experiment envelope exceeded at '+str(t+h))
        row=[t,current,bus,battery.soc,battery.polarization_v,estimated,mv,mi,mb,age,request,
             out['charge'],out['discharge'],command,reference,out['state'],out['reason'],out['reset_accepted'],
             int(target),int(actual),int(feedback),int(driver_fault),applied,pi.integral_v,int(permitted),
             metrics['mean_current_a'],metrics['charge_as'],metrics['energy_residual_j'],metrics['bus_energy_residual_j'],
             metrics['battery_terminal_energy_j'],metrics['source_energy_j'],metrics['load_energy_j'],metrics['path_loss_j'],
             metrics['battery_internal_loss_j'],metrics['inductor_energy_change_j'],metrics['capacitor_energy_change_j'],
             accepted,int(target and (duty<=.05 or duty>=.95)),int(good),.005*current*current,.05*bus*bus,
             metrics['effective_duty'],metrics['conduction_s']]
        rows.append(row)
        if step<n:
            battery,current,bus=updated,next_i,next_v;mean=metrics['mean_current_a'];previous_bias=bias
    return rows


def evaluate(c,rows):
    """Independent physical budgets, temporal contracts and invariants, not a simulator copy."""
    ix=INDEX;h=c['h'];n=round(c['duration']/h);k=c['kind']
    def col(name):return [r[ix[name]] for r in rows]
    def at(t):return rows[round(t/h)]
    def val(t,name):return at(t)[ix[name]]
    checks={}
    checks['complete_finite']=len(rows)==n+1 and all(len(r)==len(COLUMNS) and all(math.isfinite(x) for x in r) and abs(r[0]-j*h)<=1e-12 for j,r in enumerate(rows))
    checks['charge_budget']=abs(col('soc')[-1]-(.6-math.fsum(col('charge_as'))/36000))<=1e-10
    checks['estimate_budget']=all(abs(r[ix['estimated_soc']]-(.6-r[ix['accepted_charge']]/36000))<=1e-10 for r in rows)
    checks['energy_budget']=abs(math.fsum(col('energy_residual')))<=1e-7 and math.fsum(map(abs,col('energy_residual')))<=1e-7 and math.fsum(map(abs,col('bus_residual')))<=1e-7
    checks['losses']=min(col('path_loss'))>=0 and min(col('internal_loss'))>=0
    checks['stored_energy']=all(abs(r[ix['stored_l']]-.005*r[1]**2)<1e-10 and abs(r[ix['stored_c']]-.05*r[2]**2)<1e-10 for r in rows)
    checks['interval_budgets']=all(abs(rows[j+1][3]-r[3]+r[ix['charge_as']]/36000)<1e-12 and
        abs(rows[j+1][ix['stored_l']]-r[ix['stored_l']]-r[ix['delta_l']])<1e-9 and
        abs(rows[j+1][ix['stored_c']]-r[ix['stored_c']]-r[ix['delta_c']])<1e-9 for j,r in enumerate(rows[:-1]))
    checks['state_invariants']=all((r[ix['state']]!=1 or r[ix['charge']]==r[ix['discharge']]==1) and
        (r[ix['state']] not in (0,4,5,6) or r[ix['charge']]==r[ix['discharge']]==r[ix['command']]==0) for r in rows)
    checks['permission_gate']=all((r[ix['command']]<=0 or r[ix['discharge']]) and (r[ix['command']]>=0 or r[ix['charge']]) and
        (not r[ix['target']] or r[ix['valid']] and r[ix['bus_permitted']] and abs(r[ix['measured_current']])<=15) for r in rows)
    checks['bounds']=max(map(abs,col('reference')))<=7+1e-12 and all(not r[ix['actual']] or .05-1e-12<=r[ix['duty']]<=.95+1e-12 for r in rows)
    checks['restart_slew']=all(not rows[j][ix['target']] or abs(rows[j][ix['reference']]-rows[j-1][ix['reference']])<=100*h+1e-10 for j in range(1,len(rows)))
    checks['no_initial_current']=all(r[1]==0 for r in rows if r[0]<.05)
    nominal=k in ('discharge','charge','reverse','load_step','reference_step','bias','delayed')
    if nominal:
        windows=[r for r in rows if r[0]>=.45 and (k!='reverse' or r[0]<1 or r[0]>=1.4) and
                 (k not in ('reference_step','load_step') or r[0]<.5 or .9<=r[0]<1 or r[0]>=1.4)]
        checks['tracking']=max(abs(r[1]-(max(-7,min(7,r[ix['request']]))-(.05 if k=='bias' else 0))) for r in windows)<=.05
        checks['nominal_envelope']=min(col('bus'))>=90 and max(col('bus'))<=102 and max(map(abs,col('current')))<=8.5
        checks['no_false_fault']=max(col('driver_fault'))==0 and val(2,'state')==1
    directional={'overvoltage':('charge',2,1),'undervoltage':('discharge',3,-1),'high_soc':('charge',2,1),'low_soc':('discharge',3,-1)}
    if k in directional:
        permission,state,sign=directional[k]
        checks['directional_detection']=val(.5,permission)==0 and val(.5,'state')==state and val(.5,'target')==0
        checks['opposite_direction']=sign*val(1.2,'current')>2.9 and val(1.2,permission)==0
    global_faults=('discharge_oc','charge_oc','invalid','stale','simultaneous','unsafe_reset','held_reset','repeated')
    if k in global_faults:
        checks['fast_inhibit']=val(.5 if k!='stale' else .5012,'target')==0
        trip=.52 if k in ('discharge_oc','charge_oc','unsafe_reset','held_reset','repeated') else .51 if k=='stale' else .5
        checks['latched']=val(trip,'state')==4 and (k in ('unsafe_reset','repeated') or val(2,'state')==4)
    resets=[r[0] for j,r in enumerate(rows) if r[ix['reset_accepted']] and (j==0 or rows[j-1][ix['reset_accepted']]==0)]
    if k in ('unsafe_reset','repeated','held_reset'):
        expected=[] if k=='held_reset' else [.9,1.7] if k=='repeated' else [.9]
        checks['reset_edges']=len(resets)==len(expected) and all(abs(a-b)<1e-12 for a,b in zip(resets,expected))
        checks['unsafe_reset_denied']=val(.52,'reset_accepted')==0
        if expected:checks['recovery_dwell']=all(val(t+.02,'charge')==0 and val(t+.03,'charge')==1 for t in expected)
    if k in ('shutdown','slow_driver','stuck_enabled'):
        checks['shutdown']=val(.5,'target')==0 and val(.5,'state')==6
    if k in ('stuck_enabled','feedback_failure'):
        checks['driver_diagnosis']=val(.5052,'driver_fault')==1
        if k=='stuck_enabled':checks['failed_interruption_visible']=val(.8,'actual')==1 and abs(val(.8,'current'))>.1
    elif k!='bus_excess':checks['no_driver_false_fault']=max(col('driver_fault'))==0
    # Check every loaded commanded disable, excluding explicitly nonresponsive driver.
    decays=[];events=[]
    for j in range(1,len(rows)):
        if rows[j-1][ix['target']] and not rows[j][ix['target']] and abs(rows[j][1])>.1:
            if k=='stuck_enabled':
                events.append(dict(command_s=rows[j][0],actual_off_s=None,zero_current_s=None,outcome='FAILED_TO_INHIBIT'));continue
            off=next((m for m in range(j,min(len(rows),j+round(.006/h)+1)) if rows[m][ix['actual']]==0),None)
            good=off is not None and abs(rows[off][0]-rows[j][0]-(.004 if k=='slow_driver' else .002))<=h+1e-12
            if off is not None:
                zero=next((m for m in range(off,min(len(rows),off+round(.02/h)+1)) if abs(rows[m][1])<=1e-6),None)
                good=good and abs(rows[off][1])>1e-6 and zero is not None
            else:zero=None
            events.append(dict(command_s=rows[j][0],current_at_command_a=rows[j][1],actual_off_s=None if off is None else rows[off][0],
                zero_current_s=None if zero is None else rows[zero][0],decay_s=None if zero is None or off is None else rows[zero][0]-rows[off][0]))
            decays.append(bool(good))
    checks['physical_decay']=all(decays)
    if k in ('shutdown','slow_driver','invalid','discharge_oc','charge_oc','overvoltage','undervoltage','high_soc','low_soc'):checks['loaded_decay_exercised']=bool(decays)
    if k=='bus_excess':
        crossed=next((j for j,r in enumerate(rows) if r[2]>108),None)
        checks['bus_trip']=crossed is not None and rows[crossed][ix['bus_permitted']]==0 and max(col('bus'))<=120
        if crossed is not None:checks['bus_energy_retained']=rows[crossed][ix['stored_c']]>583 and val(2,'bus')>108
    metrics=dict(peak_current_a=max(map(abs,col('current'))),minimum_bus_v=min(col('bus')),maximum_bus_v=max(col('bus')),
                 bus_overshoot_above_96_v=max(col('bus'))-96,energy_sum_abs_j=math.fsum(map(abs,col('energy_residual'))),
                 energy_signed_j=math.fsum(col('energy_residual')),saturation_duration_s=sum(col('saturation')[:-1])*h,
                 resets_s=resets,final_current_a=col('current')[-1],final_bus_v=col('bus')[-1],final_soc=col('soc')[-1],
                 tracking_max_a=max((abs(r[1]-r[ix['reference']]) for r in rows if r[0]>.4),default=0),
                 outcome='ACTUATOR_FAILED_TO_INHIBIT' if k=='stuck_enabled' else 'COMPLETED')
    metrics['disable_events']=events
    metrics['driver_fault_time_s']=next((r[0] for r in rows if r[ix['driver_fault']]),None)
    metrics['first_protective_state_s']=next((r[0] for r in rows if r[ix['state']] in (4,6) and r[0]>=.5-1e-12),None)
    # A raw-OC SAFE_SHUTDOWN display is not yet a global latched fault.
    metrics['global_latch_time_s']=next((r[0] for r in rows if (r[ix['state']]==4 or r[ix['state']]==6 and r[ix['reason']]==7) and r[0]>=.5-1e-12),None)
    metrics['bus_trip_time_s']=next((r[0] for r in rows if not r[ix['bus_permitted']]),None)
    if nominal:metrics['settled_tracking_max_a']=max(abs(r[1]-(max(-7,min(7,r[ix['request']]))-(.05 if k=='bias' else 0))) for r in windows)
    return checks,metrics
