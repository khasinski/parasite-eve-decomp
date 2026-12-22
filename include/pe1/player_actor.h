#ifndef PE1_PLAYER_ACTOR_H
#define PE1_PLAYER_ACTOR_H

/* The player's actor word, owned by field/actor_collision.c, as the battle
 * code sees it. g_PlayerEntity is the FieldActor view of the same word and
 * g_PlayerEntityRecord its record view (pe1/battle_word_records.h). */
extern struct BattleEntity *g_PlayerActor;

#endif /* PE1_PLAYER_ACTOR_H */
