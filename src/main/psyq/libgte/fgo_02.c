/* ASSEMBLER: GNU */
/* PSY-Q LIBGTE FGO_02: RotMatrixYXZ. */

#include "pe1/gte_sine_table.h"
#include "pe1/gte_types.h"
#include "pe1/psyq_nop.h"

/* Q12 rotation with retail wrap/rounding order. Pins and empty HI/LO
 * scheduling constraints are tracked matching debt. The NOP slots reproduce
 * the handwritten LIBGTE schedule and are not debt.
 * Provenance: configs/USA/psyq_provenance.json (LIBGTE FGO objects).
 */
GteMatrix *RotMatrixYXZ(GteShortVector *angles, GteMatrix *matrix) {
    register GteMatrix *result;
    unsigned long long product;
    unsigned low;
    register s32 cx asm("$8");
    register s32 cy asm("$9");
    register s32 cz asm("$10");
    register s32 sx asm("$11");
    register s32 sy asm("$12");
    register s32 sz asm("$13");
    register s32 value asm("$14");
    register s32 angle asm("$15");
    register s32 temp asm("$24");
    register s32 word asm("$25");
    /* Decode packed sine/cosine for each signed angle. */
    angle = angles->x;
    result = matrix;
    word = angle & 0xFFF;
    if (angle < 0) {
    angle = 0U - angle;
    if (angle < 0)
        asm volatile("" : : : "15");
    else
        angle &= 0xfff;
    asm volatile("" : : : "24");

    temp = angle << 2;
    word = GTE_SINE_WORD_AT_OFFSET(temp);
    PE1_NOP_MEMORY_DEP("r", word);
    value = word << 16;
    value = value >> 16;
    sx = 0U - value;
    cx = word >> 16;
    } else {
    temp = word << 2;
        word = GTE_SINE_WORD_AT_OFFSET(temp);
        PE1_NOP_MEMORY_DEP("r", word);
        temp = word << 16;
        sx = temp >> 16;
        value = 0U - sx;
        cx = word >> 16;
        asm volatile("" : "=r"(cx) : "0"(cx));
    }
x_ready:;
    angle = angles->y;
    word = angle & 0xFFF;
    if (angle < 0) {
    angle = 0U - angle;
    if (angle < 0)
        asm volatile("" : : : "15");
    else
        angle &= 0xfff;
    asm volatile("" : : : "24");

    temp = angle << 2;
    word = GTE_SINE_WORD_AT_OFFSET(temp);
    PE1_NOP_MEMORY_DEP("r", word);
    temp = word << 16;
    temp = temp >> 16;
    sy = 0U - temp;
    cy = word >> 16;
    } else {
    temp = word << 2;
        word = GTE_SINE_WORD_AT_OFFSET(temp);
        PE1_NOP_MEMORY_DEP("r", word);
        temp = word << 16;
        sy = temp >> 16;
        cy = word >> 16;
        asm volatile("" : "=r"(cy) : "0"(cy));
    }
y_ready:;
    product = GTE_MULTU(sy, cx);
    angle = angles->z;
    matrix->m[1][2] = value;
    asm volatile("" : "=l"(low) : "x"(product));
    temp = low;
    value = temp >> 12;
    product = GTE_MULTU(cy, cx);
    asm volatile("" : "=r"(temp) : "0"(temp));
    matrix->m[0][2] = value;
    word = angle & 0xFFF;
    if (angle < 0) {
    asm volatile("" : "=l"(low) : "x"(product));
    temp = low;
    value = temp >> 12;
    matrix->m[2][2] = value;
    asm volatile("" : "=r"(temp) : "0"(temp));
    angle = 0U - angle;
    if (angle < 0)
        asm volatile("" : : : "15");
    else
        angle &= 0xfff;
    asm volatile("" : : : "24");

    temp = angle << 2;
    word = GTE_SINE_WORD_AT_OFFSET(temp);
    PE1_NOP_MEMORY_DEP("r", word);
    temp = word << 16;
    temp = temp >> 16;
    sz = 0U - temp;
    cz = word >> 16;
    } else {
    asm volatile("" : "=l"(low) : "x"(product));
        angle = low;
        value = angle >> 12;
        matrix->m[2][2] = value;
        asm volatile("" : "=r"(angle) : "0"(angle));
        temp = word << 2;
        word = GTE_SINE_WORD_AT_OFFSET(temp);
        PE1_NOP_MEMORY_DEP("r", word);
        temp = word << 16;
        sz = temp >> 16;
        cz = word >> 16;
        asm volatile("" : "=r"(cz) : "0"(cz));
    }
z_ready:;
    product = GTE_MULTU(sz, cx);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    value = angle >> 12;
    matrix->m[1][0] = value;
    asm volatile("" : "=r"(angle) : "0"(angle));
    product = GTE_MULTU(cz, cx);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    asm volatile("" : "=r"(angle) : "0"(angle));
    value = angle >> 12;
    PE1_NOP_MEMORY_DEP("r", value);
    product = GTE_MULTU(sy, sx);
    matrix->m[1][1] = value;
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    asm volatile("" : "=r"(angle) : "0"(angle));
    temp = angle >> 12;
    product = GTE_MULTU(temp, sz);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    asm volatile("" : "=r"(angle) : "0"(angle));
    value = angle >> 12;
    PE1_NOP_MEMORY_DEP("r", value);
    product = GTE_MULTU(cy, cz);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    asm volatile("" : "=r"(angle) : "0"(angle));
    word = angle >> 12;
    angle = word + value;
    asm volatile("" : "=r"(angle) : "0"(angle));
    product = GTE_MULTU(cy, sz);
    matrix->m[0][0] = angle;
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    value = low;
    asm volatile("" : "=r"(value) : "0"(value));
    word = value >> 12;
    angle = 0U - word;
    asm volatile("" : "=r"(angle) : "0"(angle));
    product = GTE_MULTU(temp, cz);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    value = low;
    asm volatile("" : "=r"(value) : "0"(value));
    word = value >> 12;
    value = angle + word;
    asm volatile("" : "=r"(value) : "0"(value));
    product = GTE_MULTU(cy, sx);
    matrix->m[0][1] = value;
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    asm volatile("" : "=r"(angle) : "0"(angle));
    temp = angle >> 12;
    product = GTE_MULTU(temp, cz);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    asm volatile("" : "=r"(angle) : "0"(angle));
    value = angle >> 12;
    PE1_NOP_MEMORY_DEP("r", value);
    product = GTE_MULTU(sy, sz);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    angle = low;
    asm volatile("" : "=r"(angle) : "0"(angle));
    word = angle >> 12;
    angle = word + value;
    asm volatile("" : "=r"(angle) : "0"(angle));
    product = GTE_MULTU(sy, cz);
    matrix->m[2][1] = angle;
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    value = low;
    asm volatile("" : "=r"(value) : "0"(value));
    word = value >> 12;
    angle = 0U - word;
    asm volatile("" : "=r"(angle) : "0"(angle));
    product = GTE_MULTU(temp, sz);
    PE1_NOP_MEMORY_DEP("x", product);
    PE1_NOP_MEMORY_DEP("x", product);
    asm volatile("" : "=l"(low) : "x"(product));
    value = low;
    asm volatile("" : "=r"(value) : "0"(value));
    word = value >> 12;
    value = angle + word;
    matrix->m[2][0] = value;
    PE1_NOP_MEMORY_DEP("r", value);
    return result;
}
