"""Separate synthetic directional supervisor. Original Bms is unchanged."""
import math

STATE_NAMES=('INIT','NORMAL','CHARGE_INHIBITED','DISCHARGE_INHIBITED','FAULT_LATCHED','RECOVERY','SAFE_SHUTDOWN')

class DirectionalBms:
    def __init__(self):
        # boot, high/low inhibit, global reason, OC/safe/recovery counts, reset, mode
        self.memory=[0]*9

    def update(self,voltage,current,soc,request,reset=False,shutdown=False):
        boot,high,low,fault,oc,safe_count,recovery,previous_reset,previous_mode=self.memory
        values=(voltage,current,soc,request)
        try:
            valid=(all(not isinstance(v,bool) and isinstance(v,(int,float)) and math.isfinite(v) for v in values)
                   and isinstance(reset,bool) and isinstance(shutdown,bool))
        except OverflowError:
            # Python integers outside binary64 cannot represent observations.
            valid=False
        valid=valid and 0<voltage<100 and 0<=soc<=1
        edge=reset is True and previous_reset==0
        critical=valid and (voltage<40 or voltage>72)
        over=valid and abs(current)>15
        neutral=(valid and not shutdown and 46.4<=voltage<=67.2 and .12<=soc<=.88
                 and abs(current)<=.1 and abs(request)<=.1)
        safe_count=min(5,safe_count+1) if neutral else 0
        oc=min(2,oc+1) if over else 0
        if valid:
            high=int(high or voltage>68.8 or soc>.9)
            low=int(low or voltage<44.8 or soc<.1)
        candidate=(7 if shutdown is True else 1 if not valid else 6 if critical else
                   (2 if current>0 else 3) if oc>=2 else 4 if high and low else 0)
        if not fault: fault=candidate
        charge=discharge=accepted=0
        reason=fault
        if fault:
            if edge and neutral and safe_count>=5:
                fault=high=low=0;boot=3;recovery=0;mode=5;reason=8;accepted=1
            else:mode=6 if shutdown is True else 4
        elif over:
            mode=6;reason=2 if current>0 else 3;recovery=0
        elif boot<3:
            boot=min(3,boot+1) if neutral else 0
            if boot>=3: high=low=0
            mode=1 if boot>=3 else 0;reason=0 if mode==1 else 9
            charge=discharge=int(mode==1)
        elif previous_mode==5:
            recovery=min(3,recovery+1) if neutral else 0
            if recovery>=3:
                high=low=0;mode=1;reason=0;charge=discharge=1;recovery=0
            else:mode=5;reason=8
        elif previous_mode==6:
            mode=5;reason=8;recovery=0
        elif high or low:
            if neutral:
                mode=5;reason=8;recovery=1
            else:
                mode=2 if high else 3;reason=10 if high else 11
                charge=int(not high);discharge=int(not low);recovery=0
        else:
            mode=1;reason=0;charge=discharge=1;recovery=0
        command=0.
        if valid and ((request<0 and charge) or (request>0 and discharge)):
            command=max(-15.,min(15.,request))
        self.memory=[boot,high,low,fault,oc,safe_count,recovery,int(reset is True),mode]
        return dict(charge=charge,discharge=discharge,command_a=command,state=mode,
                    reason=reason,reset_accepted=accepted)
