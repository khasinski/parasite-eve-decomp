#ifndef MENU_MEMCARD_LINK_H
#define MENU_MEMCARD_LINK_H

#include "pe1/field_sprite_draw.h"
#include "pe1/field_texture_tables.h"
#include "pe1/fieldfx_callback_list.h"
#include "pe1/fieldfx_calls.h"
#include "pe1/fieldfx_task_pool.h"
#include "pe1/gte.h"
#include "pe1/player_actor.h"

#include "menu_memcard_offset.h"
#include "menu_memcard_pulse.h"

typedef struct MemcardLinkColor { u8 bytes[4]; } MemcardLinkColor;
typedef struct MemcardLinkState { s16 phase, timer, opacity, reserved06; GteRotation rotation; } MemcardLinkState;
typedef struct MemcardLinkChannel { s32 reserved[2]; void *slots; } MemcardLinkChannel;
extern MemcardLinkColor g_MenuCardLinkColor1, g_MenuCardLinkColor2;
extern s16 g_MenuCardLinkJointA, g_MenuCardLinkJointB;

s32 MenuCard_LinkEffect(s32 mode, MemcardLinkState *state);

#endif
