/* ASSEMBLER: GNU */
/* PSY-Q LIBAPI PATCH, part 2 of 2: _patch_pad. */

#include "pe1/psyq_asm.h"

/*
 * PSY-Q LIBAPI PATCH: _patch_pad. EnablePAD and
 * DisablePAD from the same object are reconstructed in psyq/libapi/patch.c.
 * Assembler source: ra is parked in a static word, the B0 table is fetched
 * inline through the t2/t1 BIOS call protocol, and the kernel pad hooks are
 * addressed with trapping addi.
 */

/* The two saved kernel hook addresses; macros do not reach into asm text. */
#ifdef VERSION_JP
#define PATCH_PAD_HOOK_0 "jtbl_800A2F88"
#define PATCH_PAD_HOOK_1 "jtbl_800A2F8C"
#else
#define PATCH_PAD_HOOK_0 "jtbl_800A34C8"
#define PATCH_PAD_HOOK_1 "jtbl_800A34CC"
#endif

PSYQ_ASM_OBJECT(LIBAPI, PATCH)

PSYQ_ASM_FUNCTION(_patch_pad,
    "    lui     $at, %hi(g_PatchPadSavedRa)\n"
    "    sw      $ra, %lo(g_PatchPadSavedRa)($at)\n"
    "    jal     EnterCriticalSection\n"
    "    nop\n"
    "    addiu   $t1, $zero, 0x57\n"
    "    addiu   $t2, $zero, 0xB0\n"
    "    jalr    $t2\n"
    "    nop\n"
    "    lw      $v0, 0x16C($v0)\n"
    "    addiu   $t1, $zero, 0xB\n"
    "    addi    $v1, $v0, 0x884\n"
    "    lui     $at, %hi(" PATCH_PAD_HOOK_0 ")\n"
    "    sw      $v1, %lo(" PATCH_PAD_HOOK_0 ")($at)\n"
    "    addi    $v1, $v0, 0x894\n"
    "    lui     $at, %hi(" PATCH_PAD_HOOK_1 ")\n"
    "    sw      $v1, %lo(" PATCH_PAD_HOOK_1 ")($at)\n"
    ".Lclear:\n"
    "    sw      $zero, 0x594($v0)\n"
    "    addiu   $v0, $v0, 0x4\n"
    "    addiu   $t1, $t1, -0x1\n"
    "    bnez    $t1, .Lclear\n"
    "    nop\n"
    "    jal     FlushCache\n"
    "    nop\n"
    "    lui     $ra, %hi(g_PatchPadSavedRa)\n"
    "    lw      $ra, %lo(g_PatchPadSavedRa)($ra)\n"
    "    nop\n"
    "    jr      $ra\n"
    "    nop\n");

unsigned int gap_pad_Pad_DequeueHandler_tail_6EA9C[] __attribute__((section(".text"))) = {
    0x00000000,
    0x00000000,
};
