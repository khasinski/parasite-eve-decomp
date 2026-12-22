#ifndef PE1_FIELD_TEXTURED_STRIP_H
#define PE1_FIELD_TEXTURED_STRIP_H

#include "common.h"
#include "pe1/field_sprite_state.h"
#include "pe1/field_textured_chain_node.h"
#include "pe1/fieldfx_scratch.h"
#include "pe1/gte_types.h"
#include "pe1/psyq_gpu.h"
#include "pe1/render_tint.h"

/* Field engine textured strip (FieldFx_DrawTexturedStrip): consecutive nodes joined by
 * POLY_FT4 segments, each node's two edge points projected with
 * RotTransPers4 and textured from a 16x16 cell grid. */

typedef struct FieldTexturedStrip {
    /* 0x00 */ FieldStripNode *nodes;
    /* 0x04 */ s16 count;
    /* 0x06 */ u8 pad06[8];
    /* 0x0E */ s16 collision_step; /* Advances the active collision segment. */
    /* 0x10 */ u8 cell;
    /* 0x11 */ u8 clut;
} FieldTexturedStrip;

PE1_STATIC_ASSERT(PE1_OFFSETOF(FieldTexturedStrip, collision_step) == 0x0E,
                  field_textured_strip_collision_step_offset);

/* PSY-Q POLY_FT4. */
typedef struct FieldStripPacket {
    RenderGpuTag tag;
    u8 r0, g0, b0, code;
    s16 x0, y0;
    u8 u0, v0;
    u16 clut;
    s16 x1, y1;
    u8 u1, v1;
    u16 tpage;
    s16 x2, y2;
    u8 u2, v2;
    u16 pad2;
    s16 x3, y3;
    u8 u3, v3;
    u16 pad3;
} FieldStripPacket;

typedef union FieldStripLink {
    RenderGpuTag *tag;
    u32 word;
} FieldStripLink;

#define STRIP_OT(depth) \
    ((RenderGpuTag *)(g_OtBufferPrefix.ordering[g_ActiveDrawSlot] + (depth)))

extern unsigned char *g_RenderAnimBufferBase[];

void FieldFx_ScaleColor(int scale, u8 *src, u8 *dst);
long RotTransPers4(void *v0, void *v1, void *v2, void *v3, void *sxy0,
                   void *sxy1, void *sxy2, void *sxy3, void *p, void *flag);

#endif
