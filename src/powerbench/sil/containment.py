"""Independent ideal switched secondary-commutation circuit, simulation only."""
import math

FIELDS='time soc vp inductor_current bus battery_current dump_current dump_closed isolated trip reset_denied terminal_energy source_energy load_energy r0_loss rl_loss dump_loss charge phase switch_stress rp_loss'.split()

def scenarios():
    result=[dict(id=k,kind=k,h=1e-6) for k in ('responsive','dump_failed_open','isolator_stuck','sensor_zero','common_loss','false_dump_feedback','unsafe_reset','safe_reset_denied')]
    result.append(dict(id='responsive_half',kind='responsive',h=.5e-6))
    return result

def simulate(c):
    # Independently specified steady operating point; no measured parameter fit.
    E=59.4;current_mean=3.;A=97/96;B=-97;C=-(E-.18*current_mean)*current_mean
    bus0=(-B+math.sqrt(B*B-4*A*C))/(2*A);duty=(E-.18*current_mean)/bus0
    ripple=duty*(1-duty)*bus0/(5000*.01)
    x=[.6,.12,current_mean+ripple/2,bus0]+[0.]*8
    h=c['h'];n=round(.03/h);rate=round(.0001/h);request_time=.005
    since=None;trip=None;dump=False;isolated=False;rows=[];reset_denied=False;stop=None
    def circuit(state,g,closed,opened):
        z,vp,il,v=state[:4];internal=48+19.2*z-vp;vm=g*v
        if opened:
            ib=0.;j=-il;va=vm-20*il
        elif closed:
            va=(internal-.08*il+(.08/20)*vm)/(1+.08/20);j=(va-vm)/20;ib=il+j
        else:ib=il;j=0.;va=internal-.08*ib
        return internal,vm,va,ib,j
    def rhs(state,g,closed,opened):
        z,vp,il,v=state[:4];internal,vm,va,ib,j=circuit(state,g,closed,opened)
        source=max(-25.,min(25.,97-v));load=v/96
        return [-ib/36000,(.04*ib-vp)/20,(va-vm-.1*il)/.01,(g*ib+source-load)/.1,
                (internal-.08*ib)*ib,source*v,v*load,.08*ib*ib,.1*il*il,20*j*j if closed else 0.,ib,vp*vp/.04]
    def rk4(state,g,closed,opened,dt):
        a=rhs(state,g,closed,opened);b=rhs([v+dt*q/2 for v,q in zip(state,a)],g,closed,opened)
        cc=rhs([v+dt*q/2 for v,q in zip(state,b)],g,closed,opened);dd=rhs([v+dt*q for v,q in zip(state,cc)],g,closed,opened)
        return [v+dt*(aa+2*bb+2*ccc+ddd)/6 for v,aa,bb,ccc,ddd in zip(state,a,b,cc,dd)]
    for k in range(n+1):
        t=k*h;g=int(((t+1e-12)*5000)%1<duty);kind=c['kind']
        internal,vm,va,ib,j=circuit(x,g,dump,isolated)
        if k%rate==0:
            # Separate ideal current sensor and external emergency request.
            independent_i=0. if kind=='sensor_zero' else ib
            detected=t>=request_time-1e-12 and abs(independent_i)>.5 and kind!='common_loss'
            if detected:
                if since is None:since=t
                if t-since>=.001-1e-12 and trip is None:trip=t
            else:since=None
        if trip is not None:
            dump=t-trip>=.0002-1e-12 and kind not in ('dump_failed_open','false_dump_feedback')
            feedback=dump or kind=='false_dump_feedback'
            should_open=t-trip>=.0012-1e-12 and feedback and kind!='isolator_stuck'
            if should_open and not dump:
                stop=dict(time_s=t,reason='OPEN_INDUCTOR_TOPOLOGY_REJECTED',inductor_current_a=x[2],stored_l_j=.005*x[2]**2)
                break
            isolated=bool(should_open)
        if kind in ('unsafe_reset','safe_reset_denied') and t>=(.0055 if kind=='unsafe_reset' else .02):reset_denied=True
        internal,vm,va,ib,j=circuit(x,g,dump,isolated)
        stress=max(abs(internal+20*x[2]),abs(internal-x[3]+20*x[2])) if isolated else 0.
        # State and energies are logged separately; battery current may change
        # at a commutation, while physical inductor current is never overwritten.
        if k%max(1,round(10e-6/h))==0 or k==n:
            rows.append([t,x[0],x[1],x[2],x[3],ib,j,int(dump),int(isolated),int(trip is not None),int(reset_denied),
                         x[4],x[5],x[6],x[7],x[8],x[9],x[10],g,stress,x[11]])
        if k<n:
            period=.0002;cycle=math.floor(t/period);breaks=[t,t+h]
            for m in (cycle,cycle+1):
                for edge in (m*period,(m+duty)*period):
                    if t+1e-15<edge<t+h-1e-15:breaks.append(edge)
            breaks.sort()
            for lo,hi in zip(breaks,breaks[1:]):x=rk4(x,int((((lo+hi)/2)*5000)%1<duty),dump,isolated,hi-lo)
    end=rows[-1]
    # Full-system circuit budget: terminal energy excludes the battery R0 loss.
    residual=x[4]+x[5]-x[6]-x[8]-x[9]-.005*(x[2]**2-(current_mean+ripple/2)**2)-.05*(x[3]**2-bus0**2)
    potential=lambda z:36000*(48*z+9.6*z*z)
    chemical=potential(.6)-potential(x[0]);battery_residual=chemical-x[4]-x[7]-x[11]-250*(x[1]**2-.12**2)
    scale=max(1.,abs(x[4])+abs(x[5])+abs(x[6]))
    isolation=next((r[0] for r in rows if r[8]),None);zero=next((r[0] for r in rows if isolation is not None and r[0]>=isolation and abs(r[3])<=1e-5),None)
    checks=dict(energy=abs(residual)/scale<=1e-5,battery_energy=abs(battery_residual)/max(1,abs(chemical))<=1e-5,
        charge=abs(x[0]-.6+x[10]/36000)<=1e-10,nonnegative_losses=min(x[7:10])>=0,finite=all(all(math.isfinite(v) for v in r) for r in rows))
    if kind in ('responsive','unsafe_reset','safe_reset_denied'):
        checks['mitigation']=isolation is not None and zero is not None and zero-isolation<=.008 and all(abs(r[5])<=1e-12 for r in rows if r[8])
        checks['nonzero_at_isolation']=next(abs(r[3]) for r in rows if r[8])>1.
        checks['bus_energy_retained']=.05*x[3]**2>400
        if kind!='responsive':checks['no_reclosure']=end[8]==1 and end[10]==1
        outcome='BATTERY_ISOLATED_L_DISSIPATED_BUS_ENERGIZED'
    elif kind=='false_dump_feedback':
        checks['invalid_topology_stop']=stop is not None and stop['stored_l_j']>.001 and isolation is None
        outcome='FAILED_COMMMUTATION_DOMAIN_STOP'
    else:
        checks['failed_containment_visible']=isolation is None and abs(end[5])>.5
        outcome='FAILED_TO_CONTAIN'
    metrics=dict(trip_s=trip,isolation_s=isolation,inductor_zero_s=zero,energy_residual_j=residual,battery_energy_residual_j=battery_residual,
        final_inductor_current_a=x[2],final_bus_v=x[3],bus_stored_j=.05*x[3]**2,dump_dissipation_j=x[9],outcome=outcome,stop=stop,
        peak_battery_current_a=max(abs(r[5]) for r in rows),maximum_ideal_switch_stress_v=max(r[19] for r in rows),duration_s=rows[-1][0])
    return rows,dict(status='PASS' if all(checks.values()) else 'FAIL',checks=checks,metrics=metrics)
