/* CC1_FLAGS: -G8 -g3 */
/* MASPSX_FLAGS: -G8 --use-comm-section */
/* MASPSX_FORCE_G0: 1 */

#include "common.h"
#include "pe1/akao.h"
#include "pe1/asset_find.h"
#include "pe1/battle.h"
#include "pe1/battle_reset_stats.h"
#include "pe1/battle_runtime.h"
#include "pe1/battle_setup.h"
#include "pe1/battle_status.h"
#include "pe1/battle_update.h"
#include "pe1/draw_slot_record.h"
#include "pe1/entity_animation.h"
#include "pe1/geom_state.h"
#include "pe1/gte_types.h"
#include "pe1/menu_flags.h"
#include "pe1/menu_widget.h"
#include "pe1/pm.h"
#include "pe1/scene_transition.h"
#include "pe1/textbox.h"
#include "m2c_macros.h"

#define NULL ((void *)0)

s8 Pad_GetMenuPressedBitOrDisabled(void);
struct BattleStatusPanel;
void Battle_DrawStatusPanel(s32, struct BattleStatusPanel *);
M2C_UNK Entity_ResolveDropTable(void *);                      /* static */
s16 Entity_ApplyHitAndSetAnim(void *);                 /* static */
void Entity_UpdateTimers(void);
/* Separate declarations preserve the original GCC quantities for each tail. */
/* COMMON supplies small-data metadata to MASPSX. */
s8 g_BattleHaltTimer;
unsigned char g_AyaStatusEffectTimer;


static inline u8 Battle_GetReactionTimer(void) {
    return g_BattleEnemyHoldTimer[0];
}

static inline void Battle_SetReactionTimer(u8 value) {
    g_BattleEnemyHoldTimer[0] = value;
}

void Menu_MainUpdate(s32 arg0) {
    /* The gauges are gouraud quads: vertices 0 and 2 are the left end of the
     * gradient, 1 and 3 the right end. The shade variables, and the unions
     * that also hold the player, carry a different colour channel in each
     * block below. Giving every block its own variables changes the register
     * allocation, so only the ones that do not are scoped to their block. */
    char unused_stack[0x2C0];
    s16 mirroredHp;
    s16 hpBeforeHeal;
    s16 curHpAfterHit;
    s16 curHp;
    s16 hpAfterHeal;
    s16 curHpBeforeHit;
    s32 *stateFlagsPtr;
    s32 playerEntityFlags;
    s32 expOrAcc;
    s32 newAtbRate;
    s32 newAtbStep;
    s32 newExpOrAcc;
    s32 atbGauge;
    s32 speedBits;
    s32 reactionFlags;
    s32 enemyCoreFlags;
    s32 contactAssetIndex;
    s32 hitStateFlags;
    register s32 shadeC;
    register s32 shadeB;
    register s32 shadeD;
    register union {
        s32 value;
        BattleEntity *entity;
    } shadeOrPlayer;
    register s32 phaseSlotOrShade;
    register u32 shadeA;
    u16 newHpAlive;
    register union {
        u32 value;
        BattleEntity *entity;
    } brightOrPlayer;
    u32 initialFlags;
    EnemyActionEffect *enemyEffect;
    u8 playerActionMode;
    u8 reactionTimer;
    u8 knockbackDistance;
    register Combatant *actorState;
    register Combatant *actor;
    EnemyCombatant *enemy;
    BattleEntity *entity;

    actorState = g_ActiveActor;
    stateFlagsPtr = &actorState->stateFlags;
    if (arg0 & 0xFF) {
        if (!(g_GameStateFlags & 0x100)) {
            initialFlags = actorState->stateFlags;
            newHpAlive = actorState->hpAlive + actorState->scaledOffense;
            speedBits = initialFlags & 0xC0;
            actorState->hpAlive = newHpAlive;
            if ((speedBits == 0x40) || (speedBits == 0x80)) {
                actorState->hpAlive = newHpAlive - ((actorState->scaledOffense * 2) / 5);
            } else if (initialFlags & 0x100) {
                actorState->hpAlive = newHpAlive + (actorState->scaledOffense >> 1);
            }
            actor = g_ActiveActor;
            if ((actor->exp_or_acc < actor->maxAtk) && !(*stateFlagsPtr & 0x2600)) {
                newAtbRate = actor->atbRate - 3;
                actor->atbRate = newAtbRate;
                if (newAtbRate <= 0) {
                    actor->atbRate = 1;
                }
                newAtbStep = actor->atbStep - (actor->maxAtk / (actor->atbRate * 0x64));
                actor->atbStep = newAtbStep;
                if (newAtbStep < 0x1999) {
                    actor->atbStep = 0x1999;
                }
                newExpOrAcc = g_ActiveActor->exp_or_acc + actor->atbStep;
                g_ActiveActor->exp_or_acc = newExpOrAcc;
                if (newExpOrAcc >= actor->maxAtk) {
                    actor->atbGauge = 0xF0;
                    if (g_AkaoBgmHandle[0] != 0) {
                        Akao_SendTableCommand(g_AkaoBgmHandle[0], 0x455, 0, 0x80, 0x7F);
                    }
                }
            }
        }
        if ((arg0 & 0xFF) == 1) {
            playerActionMode = g_PlayerActor->actionMode;
            if (((playerActionMode == g_ActiveActor->actionMode12) || (playerActionMode == 5)) &&
                !((g_ActiveActor->attributes->effectFlags & 0x4000) && (g_ActiveActor->stateFlags & 0x4000) &&
                  (Pad_GetMenuPressedBitOrDisabled() << 0x18) > 0)) {
                g_FieldMoveLockFlags &= ~1;
            } else if (g_PlayerActor->actionMode >= 0xEU) {
                g_FieldMoveLockFlags &= ~1;
            } else {
                g_FieldMoveLockFlags |= 1;
            }
        }
    } else {
        g_FieldMoveLockFlags |= 1;
    }
    if (g_ActiveActor->exp_or_acc < 0) {
        g_ActiveActor->exp_or_acc = 0;
    }
    if (*stateFlagsPtr & 0x2000) {
        s32 drawSlot;
        register s32 rightGreen;
        register s32 leftRed;

        phaseSlotOrShade = g_BattleFrameCounter & 3;
        if (phaseSlotOrShade == 0) {
            leftRed = 0xFF;
            shadeOrPlayer.value = 0x3D;
            shadeD = 0x81;
            shadeC = 0x83;
            rightGreen = 0x13;
            {
            asm volatile("");
            phaseSlotOrShade = g_ActiveDrawSlot;
            do { } while (0);
            shadeA = 1;
            g_BattlePeGauges[phaseSlotOrShade][1].r0 = leftRed;
            }
            g_BattlePeGauges[g_ActiveDrawSlot][1].g0 = shadeOrPlayer.value;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b0 = shadeD;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r1 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g1 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b1 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r2 = leftRed;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g2 = shadeOrPlayer.value;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b2 = shadeD;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r3 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g3 = rightGreen;
            drawSlot = g_ActiveDrawSlotRecord.slot;
            g_BattlePeGauges[drawSlot][1].b3 = shadeA;
        }
        else if (phaseSlotOrShade == 1) {
            shadeC = 0xC1;
            rightGreen = 0x28;
            {
            asm volatile("");
            phaseSlotOrShade = g_ActiveDrawSlot;
            do { } while (0);
            shadeA = 0x41;
            g_BattlePeGauges[phaseSlotOrShade][1].r0 = shadeC;
            }
            g_BattlePeGauges[g_ActiveDrawSlot][1].g0 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b0 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r1 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g1 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b1 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r2 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g2 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b2 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r3 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g3 = rightGreen;
            drawSlot = g_ActiveDrawSlotRecord.slot;
            g_BattlePeGauges[drawSlot][1].b3 = shadeA;
        }
        else if (phaseSlotOrShade == 2) {
            leftRed = 0x83;
            shadeOrPlayer.value = 0x13;
            shadeD = 1;
            shadeC = 0xFF;
            rightGreen = 0x3D;
            {
            asm volatile("");
            phaseSlotOrShade = g_ActiveDrawSlot;
            do { } while (0);
            shadeA = 0x81;
            g_BattlePeGauges[phaseSlotOrShade][1].r0 = leftRed;
            }
            g_BattlePeGauges[g_ActiveDrawSlot][1].g0 = shadeOrPlayer.value;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b0 = shadeD;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r1 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g1 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b1 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r2 = leftRed;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g2 = shadeOrPlayer.value;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b2 = shadeD;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r3 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g3 = rightGreen;
            drawSlot = g_ActiveDrawSlotRecord.slot;
            g_BattlePeGauges[drawSlot][1].b3 = shadeA;
        }
        else {
        shadeC = 0xC1;
        if (phaseSlotOrShade == 3) {
            shadeC = 0xC1;
            rightGreen = 0x28;
            {
            asm volatile("");
            phaseSlotOrShade = g_ActiveDrawSlot;
            do { } while (0);
            shadeA = 0x41;
            g_BattlePeGauges[phaseSlotOrShade][1].r0 = shadeC;
            }
            g_BattlePeGauges[g_ActiveDrawSlot][1].g0 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b0 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r1 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g1 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b1 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r2 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g2 = rightGreen;
            g_BattlePeGauges[g_ActiveDrawSlot][1].b2 = shadeA;
            g_BattlePeGauges[g_ActiveDrawSlot][1].r3 = shadeC;
            g_BattlePeGauges[g_ActiveDrawSlot][1].g3 = rightGreen;
            drawSlot = g_ActiveDrawSlot;
            g_BattlePeGauges[drawSlot][1].b3 = shadeA;
        }
        }
        if (g_PlayerActor->actionMode != 0x12) {
            ((void (*)(BattleEntity *, int, int))Entity_SetActionMode)(g_PlayerActor, 0x12U, shadeC);
        }
        if (g_BattleHaltTimer == 0x5A) {
            s32 reset_flags;
            u32 reset_operand;

            Entity_SetActionMode(g_PlayerActor, g_ActiveActor->actionMode12);
            reset_flags = *stateFlagsPtr;
            reset_operand = ~0x2000U;
            reset_flags &= reset_operand;
            reset_operand = ((union { Combatant *actor; u32 word; } *)&g_ActiveActor)->word;
            g_BattleHaltTimer = 0;
            *stateFlagsPtr = reset_flags;
            ((Combatant *)reset_operand)->exp_or_acc = 0x10000;
            g_BattlePeGauges[0][1].r0 = 0xFF;
            g_BattlePeGauges[0][1].g0 = 0x3D;
            g_BattlePeGauges[0][1].b0 = 0x81;
            g_BattlePeGauges[0][1].r1 = 0x83;
            g_BattlePeGauges[0][1].g1 = 0x13;
            g_BattlePeGauges[0][1].b1 = 1;
            g_BattlePeGauges[0][1].r2 = 0xFF;
            g_BattlePeGauges[0][1].g2 = 0x3D;
            g_BattlePeGauges[0][1].b2 = 0x81;
            g_BattlePeGauges[0][1].r3 = 0x83;
            g_BattlePeGauges[0][1].g3 = 0x13;
            g_BattlePeGauges[0][1].b3 = 1;
            g_BattlePeGauges[1][1].r0 = 0xFF;
            g_BattlePeGauges[1][1].g0 = 0x3D;
            g_BattlePeGauges[1][1].b0 = 0x81;
            g_BattlePeGauges[1][1].r1 = 0x83;
            g_BattlePeGauges[1][1].g1 = 0x13;
            g_BattlePeGauges[1][1].b1 = 1;
            g_BattlePeGauges[1][1].r2 = 0xFF;
            g_BattlePeGauges[1][1].g2 = 0x3D;
            g_BattlePeGauges[1][1].b2 = 0x81;
            g_BattlePeGauges[1][1].r3 = 0x83;
            g_BattlePeGauges[1][1].g3 = 0x13;
            g_BattlePeGauges[1][1].b3 = 1;
        } else {
            g_BattleHaltTimer += 1;
            g_PlayerActor->motionX = 0;
            g_PlayerActor->motionY = 0;
            g_PlayerActor->motionZ = 0;
        }
    }
    if (!(g_GameStateFlags & 0x100)) {
        register Combatant *timer_state;

        timer_state = g_ActiveActor;
        atbGauge = timer_state->atbGauge;
        if (atbGauge > 0) {
            atbGauge -= 1;
            timer_state->atbGauge = atbGauge;
            if (atbGauge != 0) {
                s32 drawSlot;
                register u8 rightBlue;
                register s32 rightRed;
                register s32 leftBlue;

                phaseSlotOrShade = g_BattleFrameCounter & 3;
                if (phaseSlotOrShade == 0) {
                    shadeOrPlayer.value = 0x82;
                    leftBlue = 0x36;
                    rightRed = 0x4A;
                    shadeB = 0xFF;
                    {
                    asm volatile("");
                    phaseSlotOrShade = g_ActiveDrawSlot;
                    do { } while (0);
                    rightBlue = 0x3B;
                    g_BattlePeGauges[phaseSlotOrShade][0].r0 = 0;
                    }
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g0 = shadeOrPlayer.value;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b0 = leftBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r1 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g1 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b1 = 0x3B;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r2 = 0;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g2 = shadeOrPlayer.value;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b2 = leftBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r3 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g3 = shadeB;
                    drawSlot = g_ActiveDrawSlotRecord.slot;
                    g_BattlePeGauges[drawSlot][0].b3 = rightBlue;
                }
                else if (phaseSlotOrShade == 1) {
                    rightRed = 0x25;
                    shadeB = 0xC1;
                    {
                    asm volatile("");
                    phaseSlotOrShade = g_ActiveDrawSlot;
                    do { } while (0);
                    rightBlue = 0x39;
                    g_BattlePeGauges[phaseSlotOrShade][0].r0 = rightRed;
                    }
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g0 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b0 = rightBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r1 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g1 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b1 = rightBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r2 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g2 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b2 = rightBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r3 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g3 = shadeB;
                    drawSlot = g_ActiveDrawSlotRecord.slot;
                    g_BattlePeGauges[drawSlot][0].b3 = rightBlue;
                }
                else if (phaseSlotOrShade == 2) {
                    register u8 rightBlue;

                    shadeOrPlayer.value = 0x4A;
                    leftBlue = 0xFF;
                    rightRed = 0x3B;
                    shadeB = 0x82;
                    {
                    asm volatile("");
                    phaseSlotOrShade = g_ActiveDrawSlot;
                    do { } while (0);
                    rightBlue = 0x36;
                    g_BattlePeGauges[phaseSlotOrShade][0].r0 = shadeOrPlayer.value;
                    }
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g0 = leftBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b0 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r1 = 0;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g1 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b1 = rightBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r2 = shadeOrPlayer.value;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g2 = leftBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b2 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r3 = 0;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g3 = shadeB;
                    drawSlot = g_ActiveDrawSlotRecord.slot;
                    g_BattlePeGauges[drawSlot][0].b3 = rightBlue;
                }
                else if (phaseSlotOrShade == 3) {
                    rightRed = 0x25;
                    shadeB = 0xC1;
                    {
                    asm volatile("");
                    phaseSlotOrShade = g_ActiveDrawSlot;
                    do { } while (0);
                    rightBlue = 0x39;
                    g_BattlePeGauges[phaseSlotOrShade][0].r0 = rightRed;
                    }
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g0 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b0 = rightBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r1 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g1 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b1 = rightBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r2 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g2 = shadeB;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].b2 = rightBlue;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].r3 = rightRed;
                    g_BattlePeGauges[g_ActiveDrawSlot][0].g3 = shadeB;
                    drawSlot = g_ActiveDrawSlot;
                    g_BattlePeGauges[drawSlot][0].b3 = rightBlue;
                }
                if (g_ActiveActor->exp_or_acc < g_ActiveActor->maxAtk) {
                    g_ActiveActor->atbGauge = 0;
                }
                if (g_ActiveActor->atbGauge == 0) {
                g_BattlePeGauges[0][0].r0 = 0;
                g_BattlePeGauges[0][0].g0 = 0x82;
                g_BattlePeGauges[0][0].b0 = 0x36;
                g_BattlePeGauges[0][0].r1 = 0x4A;
                g_BattlePeGauges[0][0].g1 = 0xFF;
                g_BattlePeGauges[0][0].b1 = 0x3B;
                g_BattlePeGauges[0][0].r2 = 0;
                g_BattlePeGauges[0][0].g2 = 0x82;
                g_BattlePeGauges[0][0].b2 = 0x36;
                g_BattlePeGauges[0][0].r3 = 0x4A;
                g_BattlePeGauges[0][0].g3 = 0xFF;
                g_BattlePeGauges[0][0].b3 = 0x3B;
                g_BattlePeGauges[1][0].r0 = 0;
                g_BattlePeGauges[1][0].g0 = 0x82;
                g_BattlePeGauges[1][0].b0 = 0x36;
                g_BattlePeGauges[1][0].r1 = 0x4A;
                g_BattlePeGauges[1][0].g1 = 0xFF;
                g_BattlePeGauges[1][0].b1 = 0x3B;
                g_BattlePeGauges[1][0].r2 = 0;
                g_BattlePeGauges[1][0].g2 = 0x82;
                g_BattlePeGauges[1][0].b2 = 0x36;
                g_BattlePeGauges[1][0].r3 = 0x4A;
                g_BattlePeGauges[1][0].g3 = 0xFF;
                g_BattlePeGauges[1][0].b3 = 0x3B;
                }
            } else {
                g_BattlePeGauges[0][0].r0 = 0;
                g_BattlePeGauges[0][0].g0 = 0x82;
                g_BattlePeGauges[0][0].b0 = 0x36;
                g_BattlePeGauges[0][0].r1 = 0x4A;
                g_BattlePeGauges[0][0].g1 = 0xFF;
                g_BattlePeGauges[0][0].b1 = 0x3B;
                g_BattlePeGauges[0][0].r2 = 0;
                g_BattlePeGauges[0][0].g2 = 0x82;
                g_BattlePeGauges[0][0].b2 = 0x36;
                g_BattlePeGauges[0][0].r3 = 0x4A;
                g_BattlePeGauges[0][0].g3 = 0xFF;
                g_BattlePeGauges[0][0].b3 = 0x3B;
                g_BattlePeGauges[1][0].r0 = 0;
                g_BattlePeGauges[1][0].g0 = 0x82;
                g_BattlePeGauges[1][0].b0 = 0x36;
                g_BattlePeGauges[1][0].r1 = 0x4A;
                g_BattlePeGauges[1][0].g1 = 0xFF;
                g_BattlePeGauges[1][0].b1 = 0x3B;
                g_BattlePeGauges[1][0].r2 = 0;
                g_BattlePeGauges[1][0].g2 = 0x82;
                g_BattlePeGauges[1][0].b2 = 0x36;
                g_BattlePeGauges[1][0].r3 = 0x4A;
                g_BattlePeGauges[1][0].g3 = 0xFF;
                g_BattlePeGauges[1][0].b3 = 0x3B;
            }
        }
        reactionFlags = *stateFlagsPtr;
        if (reactionFlags & 0x800000) {
            reactionTimer = Battle_GetReactionTimer() - 1;
            Battle_SetReactionTimer(reactionTimer);
            if ((reactionTimer << 0x18) <= 0) {
                *stateFlagsPtr &= 0xFF7FFFFF;
            }
        } else if (!(reactionFlags & 0x180000)) {
            entity = (BattleEntity *)g_FieldActorListHead;
            if (entity != NULL) {
                do {
                    if (entity != g_PlayerActor) {
                        {
                        register void *entityCore;

                        entityCore = entity->core;
                        if ((entityCore != NULL) && !(entity->entityFlags & 0x10)) {
                            enemy = entityCore;
                            enemyEffect = enemy->effect;
                            if ((enemyEffect != NULL) && (*stateFlagsPtr & 0x4000)) {
                                enemyCoreFlags = enemy->coreFlags;
                                if ((enemyCoreFlags < 0) && ((enemyEffect->state - 1) < 2U)) {
                                    contactAssetIndex = ((unsigned int)enemyCoreFlags >> 0x15) & 7;
                                    if (contactAssetIndex < 3) {
                                        Asset_Find08w(enemy->contactAssetIds[contactAssetIndex], 0, entity->renderObject.target_x, entity->renderObject.target_y, entity->renderObject.target_z);
                                    }
                                    *stateFlagsPtr |= 0x10000000;
                                    Entity_ResolveDropTable(entity);
                                    g_PlayerActor->motionX = 0;
                                    g_PlayerActor->motionY = 0;
                                    g_PlayerActor->motionZ = 0;
                                    {
                                    u16 rewardFactorB;
                                    s32 coreFlags;

                                    rewardFactorB = enemy->rewardFactorB;
                                    coreFlags = enemy->coreFlags;
                                    rewardFactorB = (u16) (rewardFactorB + 1);
                                    coreFlags &= 0x7FFFFFFF;
                                    enemy->coreFlags = coreFlags;
                                    enemy->rewardFactorB = rewardFactorB;
                                    }
                                    {
                                    s32 oldStateFlags;

                                    oldStateFlags = *stateFlagsPtr;
                                    g_AyaStatusEffectTimer = 0x5A;
                                    *stateFlagsPtr = oldStateFlags | 0x01000000;
                                    }
                                }
                                {
                                register Combatant *desc_state;

                                desc_state = g_ActiveActor;
                                curHpBeforeHit = (s16) desc_state->curHP;
                                if ((s16) desc_state->maxHP >= curHpBeforeHit) {
                                    register BattleEntity *player;

                                    player = g_PlayerActor;
                                    desc_state->panelA_val = (s16) (desc_state->hpMirror - curHpBeforeHit);
                                    {
                                    u16 screenX;

                                    screenX = (u16)player->renderObject.projected_x;
                                    g_ActiveActor->panelA_x = screenX;
                                    }
                                    {
                                    u16 screenY;
                                    register Combatant *desc_tail;

                                    screenY = (u16)player->renderObject.projected_y;
                                    g_ActiveActor->panelA_timer = 0x1EU;
                                    desc_tail = g_ActiveActor;
                                    desc_state->panelA_y = screenY;
                                    if (desc_tail->panelA_val == 0) {
                                        desc_tail->panelA_scale = 0;
                                    } else {
                                        desc_tail->panelA_scale = (s8) (((unsigned int)desc_tail->stateFlags >> 0xE) & 2);
                                    }
                                    }
                                    g_ActiveActor->stateFlags = g_ActiveActor->stateFlags & 0xFFFF7FFF;
                                }
                                }
                            }
                            if (entity->entityFlags & 0x02000000) {
                                hitStateFlags = *stateFlagsPtr;
                                if (!(hitStateFlags & 0x01000000) && (enemy->hpAlive > 0)) {
                                    if (!(hitStateFlags & 0x200)) {
                                        g_ActiveActor->curHP = (s16) (g_ActiveActor->curHP - enemy->contactDamage);
                                    }
                                    {
                                    s32 oldStateFlags;
                                    register Combatant *desc_state;

                                    g_AyaStatusEffectTimer = 0x5A;
                                    oldStateFlags = *stateFlagsPtr;
                                    desc_state = g_ActiveActor;
                                    *stateFlagsPtr = oldStateFlags | 0x01000000;
                                    curHpAfterHit = (s16) desc_state->curHP;
                                    if ((s16) desc_state->maxHP >= curHpAfterHit) {
                                        register BattleEntity *player;

                                        player = g_PlayerActor;
                                        desc_state->panelA_val = (s16) (desc_state->hpMirror - curHpAfterHit);
                                        {
                                        u16 screenX;

                                        screenX = (u16)player->renderObject.projected_x;
                                        desc_state->panelA_x = screenX;
                                        }
                                        {
                                        u16 screenY;
                                        register Combatant *desc_tail;

                                        screenY = (u16)player->renderObject.projected_y;
                                        desc_state->panelA_timer = 0x1EU;
                                        desc_tail = g_ActiveActor;
                                        desc_state->panelA_y = screenY;
                                        if (desc_tail->panelA_val == 0) {
                                            desc_tail->panelA_scale = 0;
                                        } else {
                                            desc_tail->panelA_scale = (s8) (((unsigned int)desc_tail->stateFlags >> 0xE) & 2);
                                        }
                                        }
                                        g_ActiveActor->stateFlags = g_ActiveActor->stateFlags & 0xFFFF7FFF;
                                    }
                                    }
                                    {
                                    register s32 clear_flags;

                                    clear_flags = 0xFFF3FFFF;
                                    g_PlayerActor->motionX = 0;
                                    g_PlayerActor->motionY = 0;
                                    g_PlayerActor->motionZ = 0;
                                    g_PlayerActor->entityFlags = g_PlayerActor->entityFlags & clear_flags;
                                    g_ActiveActor->knockbackAngle = Entity_ApplyHitAndSetAnim(entity);
                                    }
                                    g_ActiveActor->knockbackDistance = enemy->contactKnockback;
                                    g_ActiveActor->knockbackFrames = 6;
                                }
                            }
                        }
                        }
                    }
                    entity = entity->next;
                } while (entity != NULL);
            }
            {
            register Combatant *desc_state;

            desc_state = g_ActiveActor;
            curHp = (s16) desc_state->curHP;
            mirroredHp = (s16) desc_state->hpMirror;
            if (curHp < mirroredHp) {
                if ((s16) desc_state->maxHP >= curHp) {
                    register BattleEntity *player;

                    player = g_PlayerActor;
                    desc_state->panelA_val = (s16) (mirroredHp - curHp);
                    {
                    u16 screenX;

                    screenX = (u16)player->renderObject.projected_x;
                    g_ActiveActor->panelA_x = screenX;
                    }
                    {
                    u16 screenY;
                    register Combatant *desc_tail;

                    screenY = (u16)player->renderObject.projected_y;
                    g_ActiveActor->panelA_timer = 0x1EU;
                    desc_tail = g_ActiveActor;
                    desc_state->panelA_y = screenY;
                    if (desc_tail->panelA_val == 0) {
                        desc_tail->panelA_scale = 0;
                    } else {
                        desc_tail->panelA_scale = (s8) (((unsigned int)desc_tail->stateFlags >> 0xE) & 2);
                    }
                    }
                    g_ActiveActor->stateFlags = g_ActiveActor->stateFlags & 0xFFFF7FFF;
                }
                g_ActiveActor->hpMirror = g_ActiveActor->curHP;
            }
            }
        }
        *stateFlagsPtr &= ~0x4000;
        if (g_ActiveActor->knockbackFrames != 0) {
            playerEntityFlags = g_PlayerActor->entityFlags;
            if ((playerEntityFlags & 0xC0000) || (g_ActiveActor->knockbackDistance == 0)) {
                g_PlayerActor->entityFlags = playerEntityFlags & 0xFFF3FFFF;
                g_ActiveActor->knockbackFrames = 0;
                g_ActiveActor->knockbackDistance = 0U;
            } else {
                g_PlayerActor->posX.fixed = g_PlayerActor->baseX + (g_ActiveActor->knockbackDistance * rsin(g_ActiveActor->knockbackAngle) * 0x10);
                g_PlayerActor->posZ.fixed = g_PlayerActor->baseZ + (g_ActiveActor->knockbackDistance * rcos(g_ActiveActor->knockbackAngle) * 0x10);
                knockbackDistance = g_ActiveActor->knockbackDistance;
                g_ActiveActor->knockbackDistance = (u8) (knockbackDistance - (knockbackDistance / g_ActiveActor->knockbackFrames));
                g_ActiveActor->knockbackFrames = (s8) ((u8) g_ActiveActor->knockbackFrames - 1);
            }
        }
        Entity_UpdateTimers();
    }
    if (g_ActiveActor->panelA_timer != 0) {
        Battle_DrawStatusPanel(0,
                               (struct BattleStatusPanel *)&g_ActiveActor->panelA_val);
        g_ActiveActor->panelA_timer = (u8) (g_ActiveActor->panelA_timer - 1);
    }
    {
    actorState = g_ActiveActor;
    hpBeforeHeal = (s16) actorState->hpMirror;
    hpAfterHeal = (s16) actorState->curHP;
    if (hpBeforeHeal < hpAfterHeal) {
        register u32 screenY;
        register s32 panelTime;

        register BattleEntity *player;

        player = g_PlayerActor;
        actorState->panelB_val = (s16) (hpAfterHeal - hpBeforeHeal);
        {
        u16 screenX;

        screenX = (u16)player->renderObject.projected_x;
        g_ActiveActor->panelB_x = screenX;
        }
        {
        screenY = (u16)player->renderObject.projected_y;
        panelTime = 0x1E;
        g_ActiveActor->panelB_timer = panelTime;
        { register Combatant *post_state; post_state = g_ActiveActor;
        actorState->panelB_y = (s16) (screenY - 8);
        post_state->panelB_flag = 1; }
        }
        g_ActiveActor->hpMirror = g_ActiveActor->curHP;
    }
    }
    actor = g_ActiveActor;
    if (actor->panelB_timer != 0) {
        Battle_DrawStatusPanel(0, (struct BattleStatusPanel *)&actor->panelB_val);
        g_ActiveActor->panelB_timer = (u8) (g_ActiveActor->panelB_timer - 1);
        actor = g_ActiveActor;
    }
    if (actor->panelAux_timer != 0) {
        Battle_DrawStatusPanel(0, (struct BattleStatusPanel *)&actor->panelAux_val);
        g_ActiveActor->panelAux_timer = (u8) (g_ActiveActor->panelAux_timer - 1);
    }
    expOrAcc = g_ActiveActor->exp_or_acc;
    g_ActiveActor->hpMirror = g_ActiveActor->curHP;
    if (expOrAcc <= 0) {
        *stateFlagsPtr |= 0x2000;
        if (Pad_GetMenuPressedBitOrDisabled() != g_BattleActionIndex) {
            if (g_BattleAttackPmSlot != -1) {
                Pm_SendCmd(g_BattleAttackPmSlot, 0, 0, 2, 0, 0);
                g_BattleAttackPmSlot = -1;
            }
            if (g_BattleImpactPmSlot != -1) {
                Pm_SendCmd(g_BattleImpactPmSlot, 0, 0, 2, 0, 0);
                g_BattleImpactPmSlot = -1;
            }
        }
        Battle_FlushScriptSounds();
    }
    if (g_BattleModeState == 1) {
        register s32 rightBlue;
        register u32 rightRed;
        register s32 leftAccent;

        leftAccent = 0x46;
        shadeB = 0x82;
        rightRed = 0x9F;
        brightOrPlayer.value = 0xFF;
        rightBlue = 0xF9;
        g_BattleAtbGauges[0].g0 = leftAccent;
        g_BattleAtbGauges[0].g2 = leftAccent;
        g_BattleAtbGauges[1].g0 = leftAccent;
        g_BattleAtbGauges[1].g2 = leftAccent;
        leftAccent = 0x36;
        g_BattleAtbGauges[0].r1 = rightRed;
        g_BattleAtbGauges[0].r3 = rightRed;
        g_BattleAtbMarkers[0].sprite.color.bytes.r = rightRed;
        g_BattleAtbGauges[1].r1 = rightRed;
        g_BattleAtbGauges[1].r3 = rightRed;
        g_BattleAtbMarkers[1].sprite.color.bytes.r = rightRed;
        rightRed = 0x4A;
        g_BattleAtbGauges[0].b1 = rightBlue;
        g_BattleAtbGauges[0].b3 = rightBlue;
        g_BattleAtbMarkers[0].sprite.color.bytes.b = rightBlue;
        g_BattleAtbGauges[1].b1 = rightBlue;
        g_BattleAtbGauges[1].b3 = rightBlue;
        g_BattleAtbMarkers[1].sprite.color.bytes.b = rightBlue;
        rightBlue = 0x3B;
        g_BattleAtbGauges[0].r0 = 0;
        g_BattleAtbGauges[0].b0 = shadeB;
        g_BattleAtbGauges[0].g1 = brightOrPlayer.value;
        g_BattleAtbGauges[0].r2 = 0;
        g_BattleAtbGauges[0].b2 = shadeB;
        g_BattleAtbGauges[0].g3 = brightOrPlayer.value;
        g_BattleAtbMarkers[0].sprite.color.bytes.g = brightOrPlayer.value;
        g_BattleAtbGauges[1].r0 = 0;
        g_BattleAtbGauges[1].b0 = shadeB;
        g_BattleAtbGauges[1].g1 = brightOrPlayer.value;
        g_BattleAtbGauges[1].r2 = 0;
        g_BattleAtbGauges[1].b2 = shadeB;
        g_BattleAtbGauges[1].g3 = brightOrPlayer.value;
        g_BattleAtbMarkers[1].sprite.color.bytes.g = brightOrPlayer.value;
        g_BattlePeGauges[0][0].r0 = 0;
        g_BattlePeGauges[0][0].g0 = shadeB;
        g_BattlePeGauges[0][0].b0 = leftAccent;
        g_BattlePeGauges[0][0].r1 = rightRed;
        g_BattlePeGauges[0][0].g1 = brightOrPlayer.value;
        g_BattlePeGauges[0][0].b1 = rightBlue;
        g_BattlePeGauges[0][0].r2 = 0;
        g_BattlePeGauges[0][0].g2 = shadeB;
        g_BattlePeGauges[0][0].b2 = leftAccent;
        g_BattlePeGauges[0][0].r3 = rightRed;
        g_BattlePeGauges[0][0].g3 = brightOrPlayer.value;
        g_BattlePeGauges[0][0].b3 = rightBlue;
        g_BattlePeGauges[1][0].r0 = 0;
        g_BattlePeGauges[1][0].g0 = shadeB;
        g_BattlePeGauges[1][0].b0 = leftAccent;
        g_BattlePeGauges[1][0].r1 = rightRed;
        g_BattlePeGauges[1][0].g1 = brightOrPlayer.value;
        g_BattlePeGauges[1][0].b1 = rightBlue;
        g_BattlePeGauges[1][0].r2 = 0;
        g_BattlePeGauges[1][0].g2 = shadeB;
        g_BattlePeGauges[1][0].b2 = leftAccent;
        g_BattlePeGauges[1][0].r3 = rightRed;
        g_BattlePeGauges[1][0].g3 = brightOrPlayer.value;
        g_BattlePeGauges[1][0].b3 = rightBlue;
    }
    if ((s16) g_ActiveActor->curHP <= 0) {
        shadeC = 0x46;
        shadeB = 0x82;
        shadeA = 0x9F;
        phaseSlotOrShade = 0xF9;
        shadeD = 0x3D;
        {
        brightOrPlayer.entity = g_PlayerActor;
        brightOrPlayer.entity->motionX = 0;
        brightOrPlayer.entity->motionY = 0;
        brightOrPlayer.entity->motionZ = 0;
        }
        brightOrPlayer.value = 0xFF;
        g_BattleAtbGauges[0].g0 = shadeC;
        g_BattleAtbGauges[0].g2 = shadeC;
        g_BattleAtbGauges[1].g0 = shadeC;
        g_BattleAtbGauges[1].g2 = shadeC;
        g_BattleAtbGauges[0].r1 = shadeA;
        g_BattleAtbGauges[0].r3 = shadeA;
        g_BattleAtbMarkers[0].sprite.color.bytes.r = shadeA;
        g_BattleAtbGauges[1].r1 = shadeA;
        g_BattleAtbGauges[1].r3 = shadeA;
        g_BattleAtbMarkers[1].sprite.color.bytes.r = shadeA;
        g_BattleAtbGauges[0].r0 = 0;
        g_BattleAtbGauges[0].b0 = shadeB;
        g_BattleAtbGauges[0].g1 = brightOrPlayer.value;
        g_BattleAtbGauges[0].b1 = phaseSlotOrShade;
        g_BattleAtbGauges[0].r2 = 0;
        g_BattleAtbGauges[0].b2 = shadeB;
        g_BattleAtbGauges[0].g3 = brightOrPlayer.value;
        g_BattleAtbGauges[0].b3 = phaseSlotOrShade;
        g_BattleAtbMarkers[0].sprite.color.bytes.g = brightOrPlayer.value;
        g_BattleAtbMarkers[0].sprite.color.bytes.b = phaseSlotOrShade;
        g_BattleAtbGauges[1].r0 = 0;
        g_BattleAtbGauges[1].b0 = shadeB;
        g_BattleAtbGauges[1].g1 = brightOrPlayer.value;
        g_BattleAtbGauges[1].b1 = phaseSlotOrShade;
        g_BattleAtbGauges[1].r2 = 0;
        g_BattleAtbGauges[1].b2 = shadeB;
        g_BattleAtbGauges[1].g3 = brightOrPlayer.value;
        g_BattleAtbGauges[1].b3 = phaseSlotOrShade;
        g_BattleAtbMarkers[1].sprite.color.bytes.g = brightOrPlayer.value;
        g_BattleAtbMarkers[1].sprite.color.bytes.b = phaseSlotOrShade;
        {
        shadeC = 0x36;
        shadeA = 0x4A;
        phaseSlotOrShade = 0x3B;
        g_BattlePeGauges[0][0].b0 = shadeC;
        g_BattlePeGauges[0][0].b2 = shadeC;
        g_BattlePeGauges[1][0].b0 = shadeC;
        g_BattlePeGauges[1][0].b2 = shadeC;
        shadeC = 0x81;
        g_BattlePeGauges[0][0].g0 = shadeB;
        g_BattlePeGauges[0][0].g2 = shadeB;
        g_BattlePeGauges[1][0].g0 = shadeB;
        g_BattlePeGauges[1][0].g2 = shadeB;
        shadeB = 0x83;
        g_BattlePeGauges[0][0].r1 = shadeA;
        g_BattlePeGauges[0][0].r3 = shadeA;
        g_BattlePeGauges[1][0].r1 = shadeA;
        g_BattlePeGauges[1][0].r3 = shadeA;
        shadeA = 0x13;
        }
        g_BattlePeGauges[0][0].b1 = phaseSlotOrShade;
        g_BattlePeGauges[0][0].b3 = phaseSlotOrShade;
        g_BattlePeGauges[1][0].b1 = phaseSlotOrShade;
        g_BattlePeGauges[1][0].b3 = phaseSlotOrShade;
        phaseSlotOrShade = 1;
        g_BattlePeGauges[0][0].r0 = 0;
        g_BattlePeGauges[0][0].g1 = brightOrPlayer.value;
        g_BattlePeGauges[0][0].r2 = 0;
        g_BattlePeGauges[0][0].g3 = brightOrPlayer.value;
        g_BattlePeGauges[1][0].r0 = 0;
        g_BattlePeGauges[1][0].g1 = brightOrPlayer.value;
        g_BattlePeGauges[1][0].r2 = 0;
        g_BattlePeGauges[1][0].g3 = brightOrPlayer.value;
        {
        g_BattlePeGauges[0][1].r0 = brightOrPlayer.value;
        g_BattlePeGauges[0][1].g0 = shadeD;
        g_BattlePeGauges[0][1].b0 = shadeC;
        g_BattlePeGauges[0][1].r1 = shadeB;
        g_BattlePeGauges[0][1].g1 = shadeA;
        g_BattlePeGauges[0][1].b1 = phaseSlotOrShade;
        g_BattlePeGauges[0][1].r2 = brightOrPlayer.value;
        g_BattlePeGauges[0][1].g2 = shadeD;
        g_BattlePeGauges[0][1].b2 = shadeC;
        g_BattlePeGauges[0][1].r3 = shadeB;
        g_BattlePeGauges[0][1].g3 = shadeA;
        g_BattlePeGauges[0][1].b3 = phaseSlotOrShade;
        g_BattlePeGauges[1][1].r0 = brightOrPlayer.value;
        g_BattlePeGauges[1][1].g0 = shadeD;
        g_BattlePeGauges[1][1].b0 = shadeC;
        g_BattlePeGauges[1][1].r1 = shadeB;
        g_BattlePeGauges[1][1].g1 = shadeA;
        g_BattlePeGauges[1][1].b1 = phaseSlotOrShade;
        g_BattlePeGauges[1][1].r2 = brightOrPlayer.value;
        g_BattlePeGauges[1][1].g2 = shadeD;
        g_BattlePeGauges[1][1].b2 = shadeC;
        g_BattlePeGauges[1][1].r3 = shadeB;
        g_BattlePeGauges[1][1].g3 = shadeA;
        g_BattlePeGauges[1][1].b3 = phaseSlotOrShade;
        }
        if (*stateFlagsPtr & 0x10000) {
            Battle_ReturnToIdle();
        }
        Draw_ResetTextboxes();
        if (Pad_GetMenuPressedBitOrDisabled() != g_BattleActionIndex) {
            if (g_BattleAttackPmSlot != -1) {
                Pm_SendCmd(g_BattleAttackPmSlot, 0, 0, 2, 0, 0);
                g_BattleAttackPmSlot = -1;
            }
            if (g_BattleImpactPmSlot != -1) {
                Pm_SendCmd(g_BattleImpactPmSlot, 0, 0, 2, 0, 0);
                g_BattleImpactPmSlot = -1;
            }
        }
        Battle_FlushScriptSounds();
        {
        register s32 clearMask;
        register s32 resultFlags;
        register s32 assetId;

        assetId = 0x46B;
        clearMask = ~0x300;
        resultFlags = g_BattleResultFlags;
        resultFlags &= clearMask;
        g_BattleResultFlags = resultFlags;
        {
            register s32 assetArg;
            register s32 playerX;
            register s32 playerY;
            register s32 playerZ;

            s16 *coordinate;

            shadeOrPlayer.entity = g_PlayerActor;
            /* posX/posY/posZ integer halves, read through a plain halfword
             * pointer: struct member reads let the scheduler hoist the
             * g_BattleModeState store above them. */
            coordinate = &shadeOrPlayer.entity->posX.parts.integer;
            playerX = *coordinate;
            coordinate = &shadeOrPlayer.entity->posY.parts.integer;
            playerY = *coordinate;
            g_BattleModeState = 3;
            coordinate = &shadeOrPlayer.entity->posZ.parts.integer;
            playerZ = *coordinate;
            assetArg = 0;
            g_BattleSaveOverlayActive = 0;
            Asset_Find08Alt(assetId, assetArg, playerX, playerY, playerZ);
        }
        }
        g_BattleEnemyEscapeFlag = 0;
        MenuWidget_InitPool();
        if (g_GeomScroll.state.flags & 0x2000) {
            Render_BeginSceneLoad();
        }
        g_GameStateFlags &= ~4;
        g_FieldMoveLockFlags |= 1;
        Entity_SetActionMode(g_PlayerActor, 0x13);
            g_ActiveActor->curHP = 0;
    }
}
