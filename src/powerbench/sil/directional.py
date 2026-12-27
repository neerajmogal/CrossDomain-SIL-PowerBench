"""Frozen supervisory stimuli and independent policy/evidence gates."""
import math
from powerbench.control.directional import DirectionalBms

BASE=[60.,0.,.6,0.,0.,0.]
OUTPUTS=('charge','discharge','command_a','state','reason','reset_accepted')

def build_cases():
    cases=[]
    def row(**changes):
        r=BASE.copy()
        for key,value in changes.items():r[('v','i','z','request','reset','stop').index(key)]=value
        return r
    def emit(name,phases,contracts=None,boot=True):
        inputs=[BASE.copy() for _ in range(3)] if boot else []
        for count,r in phases:inputs.extend([r.copy() for _ in range(count)])
        cases.append(dict(id=name,inputs=inputs,contracts=contracts or []))
    emit('normal',[(3,row(request=5)),(3,row(request=-5)),(2,row(request=100)),(2,row(request=-100))],
         [{'index':0,'state':0,'command_a':0},{'index':2,'state':1},{'index':3,'command_a':5},{'index':6,'command_a':-5},{'index':9,'command_a':15}])
    emit('startup_interrupted',[(2,row()),(1,row(request=5)),(3,row())],[{'index':1,'state':0},{'index':2,'state':0},{'index':5,'state':1}],False)
    for label,v,request in (('startup_high',69,-5),('startup_low',44,5)):
        emit(label,[(1,row(v=v)),(3,row()),(2,row(request=request))],
             [{'index':0,'state':0},{'index':3,'state':1},{'index':4,'state':1,'command_a':request}],False)
    for label,changes,state,allowed,forbidden in (
            ('overvoltage',dict(v=69),2,5,-5),('undervoltage',dict(v=44),3,-5,5),
            ('soc_high',dict(z=.91),2,5,-5),('soc_low',dict(z=.09),3,-5,5)):
        emit(label,[(1,row(**changes,request=allowed)),(1,row(**changes,request=forbidden)),(1,row(request=allowed)),(3,row())],
             [{'index':3,'state':state,'command_a':allowed},{'index':4,'command_a':0},{'index':6,'state':5},{'index':8,'state':1}])
    for label,v,z in (('v_low_exact',44.8,.6),('v_high_exact',68.8,.6),('z_low_exact',60,.1),('z_high_exact',60,.9)):
        emit(label,[(2,row(v=v,z=z,request=5))],[{'index':3,'state':1,'command_a':5}])
    for label,changes in (('v_low_out',dict(v=math.nextafter(44.8,-math.inf))),('v_high_out',dict(v=math.nextafter(68.8,math.inf))),
                           ('z_low_out',dict(z=math.nextafter(.1,-math.inf))),('z_high_out',dict(z=math.nextafter(.9,math.inf)))):
        emit(label,[(2,row(**changes,request=5))])
    for current in (15.,-15.,math.nextafter(15.,math.inf),math.nextafter(-15.,-math.inf),16.,-16.):
        label=('negative' if current<0 else 'positive')+'_'+('exact' if abs(current)==15 else 'adjacent' if abs(current)<16 else 'over')
        emit('current_'+label,[(2,row(i=current,request=5)),(5,row())])
    for sign in (1,-1):
        emit('oc_spike_'+str(sign),[(1,row(i=16*sign,request=5)),(4,row())],
             [{'index':3,'state':6,'command_a':0},{'index':4,'state':5},{'index':7,'state':1}])
    for field in ('v','i','z','request'):
        for label,value in (('nan',1e300),('positive_inf',2e300),('negative_inf',-2e300)):
            emit(field+'_'+label,[(1,row(**{field:value})),(8,row())],[{'index':3,'state':4,'reason':1},{'index':10,'state':4}])
    for label,changes in (('voltage_zero',dict(v=0)),('voltage_invalid',dict(v=100)),('soc_negative',dict(z=-.01)),('soc_invalid',dict(z=1.01)),('reset_invalid',dict(reset=2)),('shutdown_invalid',dict(stop=2))):
        emit(label,[(1,row(**changes)),(6,row())],[{'index':3,'state':4,'reason':1}])
    for label,v,reason in (('critical_low',39.,6),('critical_high',73.,6),('critical_low_exact',40.,0),('critical_high_exact',72.,0)):
        contracts=[{'index':3,'reason':reason,'state':4}] if reason else []
        emit(label,[(2,row(v=v,request=5)),(6,row())],contracts)
    emit('contradictory',[(2,row(v=69,z=.09)),(6,row())],[{'index':3,'state':4,'reason':4}])
    emit('priority_shutdown_invalid',[(1,row(v=1e300,stop=1)),(6,row())],[{'index':3,'state':6,'reason':7},{'index':4,'state':4,'reason':7}])
    emit('first_reason_retained',[(2,row(i=16)),(1,row(v=1e300,stop=1)),(6,row())],[{'index':4,'state':4,'reason':2},{'index':5,'state':6,'reason':2}])
    emit('priority_oc_conflict',[(1,row(i=16)),(1,row(i=16,v=69,z=.09)),(6,row())],[{'index':4,'reason':2}])
    emit('shutdown_reset',[(1,row(stop=1)),(5,row()),(1,row(reset=1)),(3,row())],[{'index':3,'state':6},{'index':9,'state':5,'reset_accepted':1},{'index':12,'state':1}])
    emit('held_reset_denied',[(1,row(i=1e300)),(8,row(reset=1)),(1,row()),(1,row(reset=1)),(3,row())],
         [{'index':4,'state':4,'reset_accepted':0},{'index':11,'state':4},{'index':13,'state':5,'reset_accepted':1},{'index':16,'state':1}])
    emit('recovery_interrupted',[(1,row(v=69)),(1,row()),(1,row(v=69)),(3,row())],[{'index':4,'state':5},{'index':5,'state':5},{'index':8,'state':1}])
    emit('hysteresis_band',[(1,row(v=69)),(8,row(v=68,request=-5)),(3,row())],[{'index':8,'state':2,'command_a':0},{'index':14,'state':1}])
    emit('safe_boundary_reset',[(1,row(i=1e300)),(5,row(v=46.4,z=.12,i=.1,request=.1)),(1,row(v=46.4,z=.12,i=.1,request=.1,reset=1)),(3,row())],
         [{'index':9,'state':5,'reset_accepted':1},{'index':12,'state':1}])
    emit('reset_fifth_safe',[(1,row(i=1e300)),(4,row()),(1,row(reset=1)),(3,row())],
         [{'index':7,'state':4,'reset_accepted':0},{'index':8,'state':5,'reset_accepted':1},{'index':11,'state':1}])
    return cases

def decode(row):
    return [math.nan if v==1e300 else math.inf if v==2e300 else -math.inf if v==-2e300 else v for v in row]

def reference(case):
    b=DirectionalBms();rows=[]
    for k,raw in enumerate(case['inputs']):
        v,i,z,request,reset,shutdown=decode(raw)
        # Preserve malformed numeric flags to exercise Python schema rejection.
        r=b.update(v,i,z,request,bool(reset) if reset in (0,1) else reset,bool(shutdown) if shutdown in (0,1) else shutdown)
        rows.append([k*.01]+b.memory+[r[key] for key in OUTPUTS]+[r['command_a']])
    return rows

def evaluate(case,rows,expected):
    n=len(case['inputs']);shape=len(rows)==len(expected)==n and all(len(r)==17 for r in rows)
    numeric=shape and all(all(math.isfinite(v) for v in r) for r in rows)
    time=numeric and all(abs(r[0]-k*.01)<=1e-12 for k,r in enumerate(rows))
    agreement=numeric and all(a[1:]==b[1:] for a,b in zip(rows,expected))
    gate=numeric and all(r[16]==r[12] and abs(r[16])<=15 and
                        (r[16]>=0 or r[10]==1) and (r[16]<=0 or r[11]==1) and
                        (r[13] not in (0,4,5,6) or r[10]==r[11]==r[16]==0) for r in rows)
    contracts=numeric
    for contract in case['contracts']:
        k=contract['index']
        contracts=contracts and k<len(rows) and all(rows[k][10+OUTPUTS.index(key)]==value for key,value in contract.items() if key!='index')
    latch=numeric
    for k,r in enumerate(rows):
        if k and rows[k-1][4] and not r[15]:latch=latch and r[4]==rows[k-1][4]
        if r[15]:
            u=decode(case['inputs'][k]);prev_reset=rows[k-1][8] if k else 0
            latch=latch and u[4]==1 and prev_reset==0 and r[6]==5 and r[13]==5 and r[10]==r[11]==0
    return dict(shape_and_time=time,reference_agreement=agreement,independent_gate=gate,hand_contracts=contracts,latch_reset=latch)
