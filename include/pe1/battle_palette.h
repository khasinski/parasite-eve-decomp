#ifndef PE1_BATTLE_PALETTE_H
#define PE1_BATTLE_PALETTE_H

#include "common.h"
#include "pe1/game_state.h"
#include "pe1/player_actor.h"

extern unsigned int g_GameStateFlags;
extern unsigned int g_FieldMoveLockFlags;
extern u8 g_EntityInstanceCounter;
extern s8 g_BattleLiveEnemyCount;

void Battle_FlushScriptSounds(void);
void BattleCmd_SyncActiveAmmo(void);
void Battle_SetupPlayerPalette(void);

#endif
