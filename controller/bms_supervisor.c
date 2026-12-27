/* Original portable C17 port of the frozen directional supervisor.
 * Source prepared 2026-12-25; compilation/execution remains a separate gate. */
#include "../interfaces/bms_supervisor_v1.h"
#include <float.h>
#include <math.h>
#include <stddef.h>

static void denied(PbOutput *o)
{
    unsigned int j;
    o->command_a=0.0; o->state=PB_FAULT_LATCHED; o->reason=PB_INVALID;
    o->charge_allowed=0; o->discharge_allowed=0; o->reset_accepted=0;
    for(j=0;j<3;j++) o->reserved[j]=0;
}
static int state_valid(const PbState *s)
{
    unsigned int f=s->latched_reason;
    return s->boot<=3 && s->high_inhibit<=1 && s->low_inhibit<=1 &&
        (f<=4 || f==6 || f==7) && s->oc_count<=2 && s->safe_count<=5 &&
        s->recovery_count<=3 && s->previous_reset<=1 &&
        s->previous_state<=6 && s->started<=1 && (s->started || s->next_tick==0);
}
int pb_bms_init(PbState *s)
{
    if(!s) return PB_API_NULL;
    s->boot=0; s->high_inhibit=0; s->low_inhibit=0; s->latched_reason=0;
    s->oc_count=0; s->safe_count=0; s->recovery_count=0;
    s->previous_reset=0; s->previous_state=0; s->started=0; s->next_tick=0;
    return PB_API_OK;
}
int pb_bms_step(const PbInput *input,PbState *s,PbOutput *o)
{
    PbInput u;
    unsigned int boot,high,low,fault,oc,safe_count,rec,previous_mode;
    unsigned int charge=0,discharge=0,accepted=0,mode=PB_INIT,reason,candidate=0;
    int protocol,valid,shutdown,reset,edge,over,neutral,critical;
    double command=0.0;
    if(!o) return PB_API_NULL;
    if(!input || !s) { denied(o); return PB_API_NULL; }
    u=*input;
    denied(o);
    if(!state_valid(s)) return PB_API_STATE;
    boot=s->boot; high=s->high_inhibit; low=s->low_inhibit;
    fault=s->latched_reason; previous_mode=s->previous_state; rec=s->recovery_count;
    shutdown=u.shutdown==1; reset=u.reset==1; edge=reset && !s->previous_reset;
    protocol=u.schema==PB_SCHEMA && u.quality==PB_ALL_QUALITY &&
        u.tick==s->next_tick && u.reset<=1 && u.shutdown<=1;
    valid=protocol && isfinite(u.voltage_v) && isfinite(u.current_a) &&
        isfinite(u.soc) && isfinite(u.request_a) &&
        u.voltage_v>0 && u.voltage_v<100 && u.soc>=0 && u.soc<=1;
    critical=valid && (u.voltage_v<40 || u.voltage_v>72);
    over=valid && fabs(u.current_a)>15;
    neutral=valid && !shutdown && u.voltage_v>=46.4 && u.voltage_v<=67.2 &&
        u.soc>=.12 && u.soc<=.88 && fabs(u.current_a)<=.1 && fabs(u.request_a)<=.1;
    safe_count=neutral ? (s->safe_count<5 ? s->safe_count+1U : 5U) : 0U;
    oc=over ? (s->oc_count<2 ? s->oc_count+1U : 2U) : 0U;
    if(valid) { high=high || u.voltage_v>68.8 || u.soc>.9;
                low=low || u.voltage_v<44.8 || u.soc<.1; }
    if(shutdown) candidate=PB_SHUTDOWN;
    else if(!valid) candidate=PB_INVALID;
    else if(critical) candidate=PB_CRITICAL_VOLTAGE;
    else if(oc>=2) candidate=u.current_a>0 ? PB_DISCHARGE_OC : PB_CHARGE_OC;
    else if(high && low) candidate=PB_BOTH_DIRECTIONS;
    if(!fault) fault=candidate;
    reason=fault;
    if(fault) {
        if(edge && neutral && safe_count>=5) {
            fault=0; high=0; low=0; boot=3; rec=0;
            mode=PB_RECOVERY; reason=PB_RECOVERING; accepted=1;
        } else mode=shutdown ? PB_SAFE_SHUTDOWN : PB_FAULT_LATCHED;
    } else if(over) {
        mode=PB_SAFE_SHUTDOWN;
        reason=u.current_a>0 ? PB_DISCHARGE_OC : PB_CHARGE_OC; rec=0;
    } else if(boot<3) {
        boot=neutral ? (boot<3 ? boot+1U : 3U) : 0U;
        if(boot>=3) { high=0; low=0; }
        mode=boot>=3 ? PB_NORMAL : PB_INIT;
        reason=mode==PB_NORMAL ? PB_NONE : PB_INITIALIZING;
        charge=discharge=mode==PB_NORMAL;
    } else if(previous_mode==PB_RECOVERY) {
        rec=neutral ? (rec<3 ? rec+1U : 3U) : 0U;
        if(rec>=3) {
            high=0; low=0; mode=PB_NORMAL; reason=PB_NONE;
            charge=discharge=1; rec=0;
        } else { mode=PB_RECOVERY; reason=PB_RECOVERING; }
    } else if(previous_mode==PB_SAFE_SHUTDOWN) {
        mode=PB_RECOVERY; reason=PB_RECOVERING; rec=0;
    } else if(high || low) {
        if(neutral) { mode=PB_RECOVERY; reason=PB_RECOVERING; rec=1; }
        else {
            mode=high ? PB_CHARGE_INHIBITED : PB_DISCHARGE_INHIBITED;
            reason=high ? PB_HIGH_LIMIT : PB_LOW_LIMIT;
            charge=!high; discharge=!low; rec=0;
        }
    } else { mode=PB_NORMAL; reason=PB_NONE; charge=discharge=1; rec=0; }
    if(valid && ((u.request_a<0 && charge) || (u.request_a>0 && discharge))) {
        command=u.request_a;
        if(command>15) command=15;
        if(command< -15) command=-15;
    }
    s->boot=(uint8_t)boot; s->high_inhibit=(uint8_t)high; s->low_inhibit=(uint8_t)low;
    s->latched_reason=(uint8_t)fault; s->oc_count=(uint8_t)oc;
    s->safe_count=(uint8_t)safe_count; s->recovery_count=(uint8_t)rec;
    s->previous_reset=(uint8_t)reset; s->previous_state=(uint8_t)mode;
    s->started=1; s->next_tick+=UINT32_C(1);
    o->command_a=command; o->state=(uint8_t)mode; o->reason=(uint8_t)reason;
    o->charge_allowed=(uint8_t)charge; o->discharge_allowed=(uint8_t)discharge;
    o->reset_accepted=(uint8_t)accepted;
    return PB_API_OK;
}
uint32_t pb_bms_abi(uint32_t key)
{
    switch(key) {
    case 0:return PB_SCHEMA;
    case 1:return (uint32_t)sizeof(PbInput);
    case 2:return (uint32_t)sizeof(PbOutput);
    case 3:return (uint32_t)sizeof(PbState);
    case 4:return DBL_MANT_DIG;
    case 5:return DBL_MAX_EXP;
    case 6:return FLT_RADIX;
    case 7:return 10000;
    case 8:return (uint32_t)offsetof(PbInput,tick);
    case 9:return (uint32_t)offsetof(PbInput,reset);
    case 10:return (uint32_t)offsetof(PbInput,schema);
    case 11:return (uint32_t)offsetof(PbOutput,state);
    case 12:return (uint32_t)offsetof(PbOutput,reset_accepted);
    case 13:return (uint32_t)offsetof(PbState,next_tick);
    case 14:return (uint32_t)sizeof(uint32_t);
    case 15:return (uint32_t)sizeof(double);
    case 16:return (uint32_t)_Alignof(PbInput);
    case 17:return (uint32_t)_Alignof(PbOutput);
    case 18:return (uint32_t)_Alignof(PbState);
    default:return UINT32_MAX;
    }
}
