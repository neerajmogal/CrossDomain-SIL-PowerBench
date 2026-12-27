/* Original ABI, schema 1. C implementation prepared, not compiled/verified.
 * This is not a wire serialization format. */
#ifndef PB_BMS_SUPERVISOR_V1_H
#define PB_BMS_SUPERVISOR_V1_H
#include <stdint.h>
#if defined(_WIN32) && defined(PB_BUILD_DLL)
#define PB_EXPORT __declspec(dllexport)
#else
#define PB_EXPORT
#endif
#ifdef __cplusplus
extern "C" {
#endif
enum PbStateCode {PB_INIT=0,PB_NORMAL=1,PB_CHARGE_INHIBITED=2,
    PB_DISCHARGE_INHIBITED=3,PB_FAULT_LATCHED=4,PB_RECOVERY=5,PB_SAFE_SHUTDOWN=6};
enum PbReason {PB_NONE=0,PB_INVALID=1,PB_DISCHARGE_OC=2,PB_CHARGE_OC=3,
    PB_BOTH_DIRECTIONS=4,PB_CRITICAL_VOLTAGE=6,PB_SHUTDOWN=7,
    PB_RECOVERING=8,PB_INITIALIZING=9,PB_HIGH_LIMIT=10,PB_LOW_LIMIT=11};
enum {PB_SCHEMA=1,PB_ALL_QUALITY=31};
enum {PB_API_OK=0,PB_API_NULL=1,PB_API_STATE=2};
typedef struct {
    double voltage_v,current_a,soc,request_a;
    uint32_t tick;
    uint8_t reset,shutdown,quality,schema;
} PbInput;
typedef struct {
    double command_a;
    uint8_t state,reason,charge_allowed,discharge_allowed,reset_accepted,reserved[3];
} PbOutput;
typedef struct {
    uint8_t boot,high_inhibit,low_inhibit,latched_reason,oc_count,safe_count,
        recovery_count,previous_reset,previous_state,started;
    uint32_t next_tick;
} PbState;
/* init is power-on initialization, never the controlled fault-reset command. */
PB_EXPORT int pb_bms_init(PbState *state);
/* One call consumes exactly one logical 10ms observation. Return 0 means call
 * completed, not that battery permissions are enabled. Nonzero API errors must
 * be mapped to denied actuator permissions by the harness. */
PB_EXPORT int pb_bms_step(const PbInput *input,PbState *state,PbOutput *output);
/* ABI query keys documented by the Python harness; unknown key=UINT32_MAX. */
PB_EXPORT uint32_t pb_bms_abi(uint32_t key);
#ifdef __cplusplus
}
#endif
#endif
