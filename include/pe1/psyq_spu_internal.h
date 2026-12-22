#ifndef PE1_PSYQ_SPU_INTERNAL_H
#define PE1_PSYQ_SPU_INTERNAL_H

#include "common.h"
#include "pe1/psyq_callbacks.h"
#include "pe1/psyq_spu_api.h"
#include "pe1/psyq_spu_reverb.h"
#include "pe1/psyq_types.h"

typedef PsyqVoidCallback SpuCallback;

/*
 * SPU_RXX register map from Psy-Q libspu.  The three transfer registers are
 * at the same offsets as the SDK's trans_addr, spucnt, and spustat fields.
 */
typedef struct SpuVoiceRegs {
    volatile u16 volume_left;
    volatile u16 volume_right;
    volatile u16 pitch;
    volatile u16 start_address;
    volatile u16 adsr_low;
    volatile u16 adsr_high;
    volatile u16 envelope;
    volatile u16 repeat_address;
} SpuVoiceRegs;
typedef char SpuVoiceRegsSizeCheck[(sizeof(SpuVoiceRegs) == 0x10) ? 1 : -1];

typedef struct SpuRegs {
    /* 0x000 */ SpuVoiceRegs voice[24];
    /* 0x180 */ volatile u16 master_volume_left;
    /* 0x182 */ volatile u16 master_volume_right;
    /* 0x184 */ volatile u16 reverb_volume_left;
    /* 0x186 */ volatile u16 reverb_volume_right;
    /* 0x188 */ volatile u16 key_on[2];
    /* 0x18C */ volatile u16 key_off[2];
    /* 0x190 */ volatile u16 pitch_modulation[2];
    /* 0x194 */ volatile u16 noise_enable[2];
    /* 0x198 */ volatile u16 reverb_enable[2];
    /* 0x19C */ unsigned char pad_19C[0xA];
    /* 0x1A6 */ volatile u16 trans_addr;
    /* 0x1A8 */ volatile u16 transfer_fifo;
    /* 0x1AA */ volatile u16 spucnt;
    /* 0x1AC */ volatile u16 transfer_control;
    /* 0x1AE */ volatile u16 transfer_status;
    /* 0x1B0 */ volatile u16 cd_volume_left;
    /* 0x1B2 */ volatile u16 cd_volume_right;
    /* 0x1B4 */ volatile u16 external_volume_left;
    /* 0x1B6 */ volatile u16 external_volume_right;
    /* 0x1B8 */ volatile u16 current_master_volume_left;
    /* 0x1BA */ volatile u16 current_master_volume_right;
    /* 0x1BC */ unsigned char pad_1BC[4];
    /* 0x1C0 */ volatile u16 reverb[32];
} SpuRegs;
typedef char SpuRegsSizeCheck[(sizeof(SpuRegs) == 0x200) ? 1 : -1];

/* S_INI.OBJ's 16-byte reverb state at g_SpuReverbState. Depths are signed
 * left/right halfwords; delay and feedback begin at offsets 8 and 12.
 */
typedef struct SpuReverbState {
    u32 mode;
    SpuVolume depth;
    s32 delay;
    s32 feedback;
} SpuReverbState;
typedef char SpuReverbStateSizeCheck[(sizeof(SpuReverbState) == 16) ? 1 : -1];
typedef char SpuReverbStateDepthCheck[
    ((unsigned long)&((SpuReverbState *)0)->depth == 4) ? 1 : -1];
typedef char SpuReverbStateDelayCheck[
    ((unsigned long)&((SpuReverbState *)0)->delay == 8) ? 1 : -1];
typedef char SpuReverbStateFeedbackCheck[
    ((unsigned long)&((SpuReverbState *)0)->feedback == 12) ? 1 : -1];
extern SpuReverbState g_SpuReverbState;
extern u16 _spu_voice_centerNote[24];
extern int _spu_rev_flag, _spu_rev_reserve_wa, g_SpuReverbWorkAreaWord;
extern u32 _spu_rev_offsetaddr;
extern int _spu_trans_mode;
extern int _spu_keystat, _spu_RQmask, _spu_RQvoice, _spu_env;
void _SpuInit(int mode);
void _spu_FiDMA(void);

typedef struct SpuMalloc {
    u32 addr;
    u32 size;
} SPU_MALLOC;

/* Address conversion state initialized together by _spu_init: mode 2,
 * three address bits per eight-byte unit, and a remainder mask of seven. */
typedef struct SpuAddressUnit {
    s32 mode;
    s32 shift;
    s32 bytes;
    s32 mask;
} SpuAddressUnit;
typedef char SpuAddressUnitSizeCheck[(sizeof(SpuAddressUnit) == 16) ? 1 : -1];
typedef char SpuAddressUnitShiftCheck[
    ((unsigned long)&((SpuAddressUnit *)0)->shift == 4) ? 1 : -1];
extern SpuAddressUnit _spu_mem_mode;
extern SpuRegs *_spu_RXX;
extern u32 *_spu_sys_pcr;
extern volatile u32 *g_SpuDmaMadrPtr;
/* A reverb work-area table entry as the address word SpuClearReverbWorkArea
 * keeps in the register it then reuses for the byte count. */
typedef union SpuReverbEntryAddress {
    u32 *entry;
    u32 word;
} SpuReverbEntryAddress;
extern volatile u32 *g_SpuDmaBcrPtr;
extern volatile u32 *g_SpuDmaChcrPtr;
extern s32 g_SpuDmaDirection;
extern u16 g_SpuTransferAddr;
extern u32 *g_SpuDelayRegPtr;
extern s32 _spu_isCalled;
extern s32 _spu_EVdma;
/* Shared by transfer callers and the DMA interrupt handler. */
extern SpuCallback volatile _spu_transferCallback;
SpuCallback SpuSetTransferCallback(SpuCallback callback);
extern SpuCallback volatile _spu_IRQCallback;
SpuCallback SpuSetIRQCallback(SpuCallback callback);
void _SpuCallback(SpuCallback callback);
void _SpuDataCallback(SpuCallback callback);
s32 _spu_Fr(void *address, s32 size);
u32 _spu_Fw(void *address, u32 size);
/* SPU.OBJ initialization state and its ten-halfword request buffer. */
extern int _spu_transMode, _spu_addrMode, _spu_inTransfer;
extern u16 _spu_RQ[10], _spu_dummy[];
extern char g_SpuTimeoutFormat[], g_SpuWaitResetText[];
int _spu_init(int hot);
void _spu_Fw1ts(void);
void _spu_FwriteByIO(void *address, u32 size);
void _spu_FsetDelayR(void);
void _spu_FsetDelayW(void);
void _spu_FsetRXX(u32 offset, u32 value, u32 mode);
u32 _spu_FsetRXXa(s32 offset, u32 value);
u32 _spu_FgetRXXa(u32 offset, s32 mode);
long SpuSetNoiseClock(long clock);
void SpuGetVoiceEnvelope(unsigned long voice, unsigned short *env);
extern int _spu_AllocBlockNum;
extern int _spu_AllocLastNum;
extern SPU_MALLOC *_spu_memList;

#define _spu_delay g_SpuDelayRegPtr

#endif
