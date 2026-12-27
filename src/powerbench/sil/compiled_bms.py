"""Typed BMS boundary and independent oracle; native execution is opt-in only."""
import ctypes as C
import hashlib,json,math
from pathlib import Path
from powerbench.control.directional import DirectionalBms
from powerbench.sil.directional import build_cases,decode

MEMORY=('boot','high_inhibit','low_inhibit','latched_reason','oc_count','safe_count','recovery_count','previous_reset','previous_state')
class Input(C.Structure):
    _fields_=[(n,C.c_double) for n in ('voltage_v','current_a','soc','request_a')]+[('tick',C.c_uint32)]+[(n,C.c_uint8) for n in ('reset','shutdown','quality','schema')]
class Output(C.Structure):
    _fields_=[('command_a',C.c_double)]+[(n,C.c_uint8) for n in ('state','reason','charge_allowed','discharge_allowed','reset_accepted')]+[('reserved',C.c_uint8*3)]
class State(C.Structure):
    _fields_=[(n,C.c_uint8) for n in MEMORY+('started',)]+[('next_tick',C.c_uint32)]
ABI={0:1,1:C.sizeof(Input),2:C.sizeof(Output),3:C.sizeof(State),4:53,5:1024,6:2,7:10000,
     8:Input.tick.offset,9:Input.reset.offset,10:Input.schema.offset,11:Output.state.offset,
     12:Output.reset_accepted.offset,13:State.next_tick.offset,14:4,15:8,
     16:C.alignment(Input),17:C.alignment(Output),18:C.alignment(State)}

def tagged(x):
    if isinstance(x,float) and not math.isfinite(x):return 'NaN' if math.isnan(x) else '+Inf' if x>0 else '-Inf'
    return x
def untagged(x):return {'NaN':math.nan,'+Inf':math.inf,'-Inf':-math.inf}.get(x,x) if isinstance(x,str) else x
def make_input(frame):
    values=[];bad=False
    for key in ('voltage_v','current_a','soc','request_a'):
        value=untagged(frame.get(key))
        if isinstance(value,bool) or not isinstance(value,(int,float)):value=math.nan;bad=True
        try:values.append(float(value))
        except (OverflowError,TypeError,ValueError):values.append(math.nan);bad=True
    meta=[]
    for key,default,maximum in (('tick',0,0xffffffff),('reset',0,255),('shutdown',0,255),('quality',31,255),('schema',1,255)):
        value=frame.get(key,default)
        if not isinstance(value,int) or value<0 or value>maximum:bad=True;value=0
        meta.append(value)
    if bad:meta[3]=0
    return Input(*values,*meta)

def frame(values,tick,**meta):
    out=dict(zip(('voltage_v','current_a','soc','request_a','reset','shutdown'),values));out['tick']=tick
    # Legacy numeric flags are encoded as canonical uint8 values, not passed
    # directly as raw Python bool arguments to the old supervisor.
    for key in ('reset','shutdown'):
        if isinstance(out[key],float) and out[key].is_integer():out[key]=int(out[key])
    out.update(meta);return {k:tagged(v) for k,v in out.items()}

class Oracle:
    def __init__(self):self.controller=DirectionalBms();self.next_tick=0;self.started=0
    def step(self,raw):
        u=make_input(raw);valid_frame=u.schema==1 and u.quality==31 and u.tick==self.next_tick and u.reset<=1 and u.shutdown<=1
        result=self.controller.update(u.voltage_v if valid_frame else math.nan,u.current_a,u.soc,u.request_a,u.reset==1,u.shutdown==1)
        self.started=1;self.next_tick=(self.next_tick+1)&0xffffffff
        return dict(output=result,memory=self.controller.memory.copy(),started=self.started,next_tick=self.next_tick,reserved=[0,0,0])

def vectors():
    cases=[]
    for case in build_cases():
        cases.append(dict(id=case['id'],frames=[frame(decode(r),j) for j,r in enumerate(case['inputs'])],contracts=case['contracts']))
    neutral=[60.,0.,.6,0.,0,0]
    challenges=[('finite_large',frame([60.,0.,.6,1e300,0,0],3)),
        ('bool_measurement',dict(frame(neutral,3),voltage_v=True)),
        ('wrong_tick',frame(neutral,500)),('bad_quality',frame(neutral,3,quality=15)),
        ('reserved_quality',frame(neutral,3,quality=255)),('bad_schema',frame(neutral,3,schema=2)),
        ('bad_reset_encoding',frame(neutral,3,reset=2)),('negative_tick',frame(neutral,-1)),
        ('shutdown_bad_quality',frame(neutral,3,quality=0,shutdown=1))]
    for name,bad in challenges:cases.append(dict(id='abi_'+name,frames=[frame(neutral,j) for j in range(3)]+[bad]+[frame(neutral,j) for j in range(4,11)],contracts=[]))
    return cases

def expected(case):
    oracle=Oracle();return [oracle.step(f) for f in case['frames']]

def compare(actual,reference):
    if len(actual)!=len(reference):return False
    for a,b in zip(actual,reference):
        if any(a.get(k)!=b[k] for k in ('memory','started','next_tick','reserved')):return False
        aa=a.get('output',{});bb=b['output']
        if any(aa.get(k)!=bb[k] for k in ('charge','discharge','state','reason','reset_accepted')):return False
        value=aa.get('command_a')
        if not isinstance(value,(int,float)) or not math.isfinite(value) or abs(value-bb['command_a'])>1e-10+1e-12*abs(bb['command_a']):return False
    return True

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def validate_manifest(path,root,allow_mutant=False):
    path=Path(path).resolve();root=Path(root).resolve()
    if not path.is_relative_to(root/'results'):raise ValueError('Build manifest must be inside results')
    m=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(m,dict):
        raise ValueError('Build manifest must be a JSON object')
    kinds=('powerbench_bms_controller','powerbench_bms_controller_mutant') if allow_mutant else ('powerbench_bms_controller',)
    if m.get('status')!='BUILT' or m.get('kind') not in kinds or m.get('compiler_family') not in ('gcc','clang'):raise ValueError('No permitted completed controller build')
    if m['kind'].endswith('_mutant') and (m.get('mutation') not in MUTATIONS or sha(path.parent/'mutant_source.c')!=m.get('mutated_source_sha256')):raise ValueError('Unidentified or altered mutant source')
    sources=m.get('sources')
    if not isinstance(sources,dict) or set(sources)!={'controller/bms_supervisor.c','interfaces/bms_supervisor_v1.h'}:raise ValueError('Missing controller source/header provenance')
    library_name=m.get('library')
    library_digest=m.get('library_sha256')
    if not isinstance(library_name,str) or not library_name or not isinstance(library_digest,str):
        raise ValueError('Missing or invalid binary filename/hash in build manifest')
    library=(path.parent/library_name).resolve()
    if library.parent!=path.parent or sha(library)!=library_digest:raise ValueError('Binary path/hash mismatch')
    for name,digest in sources.items():
        file=(root/name).resolve()
        if not file.is_relative_to(root) or sha(file)!=digest:raise ValueError('Source/header differs from built manifest')
    return m,library

class Library:
    def __init__(self,manifest,root,allow_mutant=False):
        self.manifest,path=validate_manifest(manifest,root,allow_mutant);self.native=C.CDLL(str(path))
        n=self.native;n.pb_bms_abi.argtypes=[C.c_uint32];n.pb_bms_abi.restype=C.c_uint32
        actual={k:n.pb_bms_abi(k) for k in ABI}
        if actual!=ABI:raise ValueError('Controller ABI/FP metadata mismatch')
        n.pb_bms_init.argtypes=[C.POINTER(State)];n.pb_bms_init.restype=C.c_int
        n.pb_bms_step.argtypes=[C.POINTER(Input),C.POINTER(State),C.POINTER(Output)];n.pb_bms_step.restype=C.c_int
    def controller(self):return Controller(self)

class Controller:
    def __init__(self,library):
        self.library=library;self.state=State();self.tick=0
        if library.native.pb_bms_init(C.byref(self.state)):raise RuntimeError('C initialization failed')
    @property
    def memory(self):return [getattr(self.state,n) for n in MEMORY]
    def step_frame(self,raw):
        u=make_input(raw);o=Output()
        status=self.library.native.pb_bms_step(C.byref(u),C.byref(self.state),C.byref(o))
        if status:raise RuntimeError('C API failed closed: '+str(status))
        self.tick=(self.tick+1)&0xffffffff
        return dict(output=dict(charge=o.charge_allowed,discharge=o.discharge_allowed,command_a=o.command_a,state=o.state,reason=o.reason,reset_accepted=o.reset_accepted),memory=self.memory,started=self.state.started,next_tick=self.state.next_tick,reserved=list(o.reserved))
    def update(self,voltage,current,soc,request,reset=False,shutdown=False):
        return self.step_frame(frame([voltage,current,soc,request,int(reset) if isinstance(reset,bool) else reset,int(shutdown) if isinstance(shutdown,bool) else shutdown],self.tick))['output']

MUTATIONS={
    'invalid_before_shutdown':('if(shutdown) candidate=PB_SHUTDOWN;\n    else if(!valid) candidate=PB_INVALID;','if(!valid) candidate=PB_INVALID;\n    else if(shutdown) candidate=PB_SHUTDOWN;'),
    'inclusive_high':('u.voltage_v>68.8','u.voltage_v>=68.8'),
    'remove_debounce':('else if(oc>=2)','else if(oc>=1)'),
    'clear_latch':('if(!fault) fault=candidate;','fault=candidate;'),
    'held_reset':('if(edge && neutral && safe_count>=5)','if((edge || reset) && neutral && safe_count>=5)'),
    'reversed_permissions':('charge=!high; discharge=!low;','charge=!low; discharge=!high;')}
