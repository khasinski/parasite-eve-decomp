# Psy-Q attribution in the progress report

Report categories follow verified linked address ranges, not decompilation
status or directory names. `configs/USA/psyq_provenance.json` records 160
signature comparisons: 153 complete SDK objects and seven function ranges.
These identify 313 current linked code units, including 178 outside `psyq/`.
Some identical SDK implementations have multiple possible object identities;
the database retains those alternatives instead of claiming an exact origin.

Each entry records SDK version, library/object, label offsets, known-byte count,
signature JSON SHA-256 and the complete retail-range SHA-256. Signature sources
are the external `psx-ruby/.tools/psyq-sigs` collection. Verification is explicit:

```
python3 tools/scripts/verify_psyq_provenance.py --sdk-dir /path/to/psyq-sigs
```

No SDK signature bytes or retail code are embedded in the metadata. Ordinary
report generation reads the checked-in attribution and needs no signature pack.
The original source-directory category remains a fallback for previously
identified SDK code whose exact library revision does not match these signatures.
Code without either form of attribution remains in `main-game`; the attribution
set is not claimed to identify every remaining SDK function.

The generator classifies a unit as SDK code only if the union of verified ranges
covers every byte of all its linked text sections. A gap or a mixed game/SDK TU
cannot acquire SDK ownership from a partial overlap. Where identity is unique,
the grid path is `main/psyq/<library>/<SDK object>/<SDK label>`. Ambiguous matches
retain a neutral path. This is grouping of actual linked units, not a claim that
we have already rebuilt every original SDK translation unit.

The four functions from 7a55a39b now use `_dirFailAuto`,
`LIBPAD_PADCMD_text_3A0`, `CQ_error_flush` and
`LIBDS_DSSYS_1_text_8B8` as link symbols. `text_*` are private signature labels,
not recovered original C names; the library/object prefixes disambiguate them.
`CQ_error_flush` and the other `CQ_*`, `DS_read_cb*`, `ER_*`, `GD_cbready`
and `StCdInterrupt2` names come from the PSY-Q 4.0 LIBDS signatures, which
keep those labels at the same position in the object where 4.3 has only
`text_*`. LIBDS statics without a 4.0 label keep the
`LIBDS_<object>_text_<offset>` form.
Their previous MemCard/CardObj/Render names no longer obscure them in function
lists. Existing source paths are still supplied separately for GitHub links.

Attribution never grants progress: original ASM and instruction-constrained C
still receive no matching base object. Whole-program semantic totals must remain
unchanged when this classification alone changes. Category percentages can
change substantially because previously misclassified SDK code moves from
`main-game` to `main-psyq`, including functions still written in ASM.

The site displays the last successfully ingested Actions report. A pushed commit
is not visible until its build/report job finishes and decomp.dev ingests it.

Validation of this correction: `make -j8 check`, all 325 tests in `make ci`,
and `make report` pass. Global credited code remains 2,400,916 bytes / 10,517
functions. Moving 238 functions into the SDK category changes `main-psyq` to
385/516 functions and 74.50% code. All four renamed functions remain at 100%.

## Symbolic stores in the two SPU setters

`SpuSetIRQCallback` and `SpuSetTransferMode` previously matched the retail
EXE after linking, but their object comparisons were below 100%. Their final
stores used a hard-coded `0x800A0000` page base and negative offsets instead
of HI16/LO16 relocations against `_spu_IRQCallback` and `_spu_transMode`.

Direct C assignments through the existing shared declarations, compiled with
stock native GCC 2.7.2 and the existing GNU assembler route, retain every
linked byte and now match the symbolic object comparisons at 100%. No report
masking, toolchain changes or new instruction macros are involved. The fake
page structure, two register pins, one empty barrier and per-function compiler
and scheduling overrides have been removed.

`test_spu_symbolic_setters.py` checks the complete 60-byte and 48-byte linked
ranges and their exact relocation offsets, types and symbols. Thus returning
to fixed addresses fails the regression even if the final EXE still matches.
This corrects report credit for two existing C reconstructions; it is not a
claim that 108 previously unimplemented code bytes were newly decompiled.

## SDK object padding

The `padding` list in `psyq_provenance.json` records 30 additional zero-filled
object tails, totaling 220 physical bytes. Every range immediately follows
`jr $ra` and its delay slot, ends at a verified complete SDK object boundary,
and contains no SDK label. `main.yaml` now represents those ranges as `pad`;
the linker retains their bytes without manufacturing one-function ASM units.
`test_psyq_padding.py` checks the manifest against the SDK boundary records and,
when retail is available, checks every zero byte and the preceding return.
The full executable SHA-1 remains the final layout and byte check.

This removes 27 spurious functions (108 reported code bytes), not 27 newly
completed decompilations. The three 8-byte tails of LIBGTE MSC02, MTX_006 and
MTX_08 (`0x8007833C`, `0x80078BDC`, `0x80078DFC`) were zero-word data units in
`.text`; they are now `pad` as well, so each of those objects is one source
file. They carried no code, so no function count changes. Padding is still included in the expected-object
coverage audit. The nonzero SDK signatures discussed below and the exception-handler
instruction templates are not included in this zero-padding correction.

## SDK signature records

The eight-byte records at `0x80073C54` and `0x80077F74` belong to the verified
`A63.OBJ` and `MSC00.OBJ` images. Their first SDK function labels are `puts`
and `InitGeom`, both at object offset eight. The records are readonly data,
not callable functions or zero padding.

The manifest places their `.psyq_signature` input sections in the original
text order. A distinct readonly section prevents the linker's earlier
`.rodata*` collection from moving them to the beginning of the executable.
Objdiff therefore counts the 16 bytes as data, while the full retail SHA-1
still verifies their exact content and placement. No code match is awarded.

## Shared vector-normalization entry points

The verified `MSC02` object labels three public entries: `VectorNormalS` at
`0x80078120`, `VectorNormal` at `0x80078134`, and `VectorNormalSS` at
`0x80078164`. The last entry was previously included in the reported extent of
`VectorNormal`. Its explicit function symbol restores the third boundary
inside the existing shared ASM unit. It remains unmatched; no bytes are added
or removed and no C progress is awarded. `VectorNormalS` branches into the
shared suffix of `VectorNormalSS`, so these entries remain in one unit.
That unit is now `psyq/libgte/msc02`, the whole MSC02 code range, reproduced
as SDK assembler (see the next section).

## PSY-Q assembler objects

The last 22 unmatched main-executable PSY-Q functions belong to eleven SDK
objects that were assembled from handwritten assembler source: LIBSN SNMAIN,
LIBGTE MSC00/MSC01/MSC02/MTX_003/MTX_006/PATCHGTE, LIBAPI PATCH/CHCLRPAD and
LIBCARD PATCH/END. The evidence for each object is in
[ASM_AND_GTE_POLICY.md](ASM_AND_GTE_POLICY.md#psy-q-assembler-objects). Their
units reproduce the original instruction text with `PSYQ_ASM_FUNCTION`
and are reported as `original_asm`, which is credited once the complete
executable matches retail, like the BIOS veneers. The 12 split ASM subsegments
became 12 C units (MSC02 and MTX_006 are now one unit each). The final build
is byte-identical.

Two runs of instruction words inside those objects are templates, not
functions: PATCHGTE's kernel exception-prologue patterns at `0x8007A1E0`,
`0x8007A1F8` and the end word at `0x8007A210`, and END's three-NOP C0-table
template with its end word at `0x8007E584..0x8007E594`. The installers compare
them with or copy them into kernel memory; the CPU never executes them at
these addresses. The old `St_DmaHandlerTemplates.c` held them as untyped
labels in `.text`, which objdiff reported as two unmatched functions. They
are now `rodata` segments in the `.psyq_text_data` linker section, the same
mechanism as the MSC00/A63 signatures, and objdiff counts their 68 bytes as
data. `LIBCARD_PATCH_3_text_84`, the LIBCARD redirect stub that `_patch_card2` installs,
stays a function like its C sibling `LIBCARD_PATCH_text_70`.

Report effect (`make report`): main-psyq goes from 465/489 to 487/487
functions and from 75300/78168 to 78128/78128 code bytes. Overall matched
functions go from 11594/11674 to 11616/11672.
