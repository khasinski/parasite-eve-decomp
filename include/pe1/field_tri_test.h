#ifndef PE1_FIELD_TRI_TEST_H
#define PE1_FIELD_TRI_TEST_H

#include "pe1/gte_types.h"
#include "pe1/player_actor.h"

/* Scratchpad work area for the floor-triangle containment test: three edge
 * vectors, the point relative to each corner, and the OP cross products. */
typedef struct FieldTriScratch {
    GteVector edge[3];  /* 0x00 */
    GteVector rel[3];   /* 0x30 */
    GteVector cross[3]; /* 0x60 */
} FieldTriScratch;

#define FIELD_TRI_SCRATCH ((FieldTriScratch *)0x1F800000)

extern FieldTriScratch *g_FieldFxTriScratch;

/* Player entity; the 16.16 field position integer halves sit at 0x2A/0x2E/0x32. */
typedef struct FieldTriEntity {
    u8 pad_00[0x28];
    struct {
        int fraction : 16;
        int integer : 16;
    } pos[3];
} FieldTriEntity;


int FieldFx_IsPointInTriangleXZ(GteShortVector *point, GteShortVector *tri);
int FieldFx_IsPlayerInTriangleXZ(GteShortVector *tri);
/* Nonzero when the player stands inside the XZ quad of four corners. */
int FieldFx_IsPlayerInQuadXZ(GteShortVector *quad);

#endif /* PE1_FIELD_TRI_TEST_H */
