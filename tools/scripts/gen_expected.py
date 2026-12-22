#!/usr/bin/env python3
"""Build the target-side objects that objdiff compares this tree against.

objdiff needs two objects per translation unit. The base side is what `make
build` compiles from C. The target side has to come from the game itself - if
it came from our own build the comparison would be a mirror and would prove
nothing. This produces the target side by running splat a second time against
an empty source tree, so every function comes back as disassembly of the
retail binary, then assembling those units with the same assembler flags the
base uses.

Symbol names need care because objdiff pairs symbols and relocations by name.
The committed symbol files know only a fraction of the names the C sources
use, so the names the C defines are read back out of the base objects and
placed at their retail addresses - the address a name gets here is computed
from the committed splat manifest, never from the current build's layout,
which need not match the retail image while decompilation is in progress.
Names and the choice of literal versus symbolic address operands may be
borrowed. Every instruction byte still comes from the retail disassembly;
literal normalization requires equality with an unrelocated base word.

Every object under expected/build/USA mirrors build/USA, so a unit's path
appears once in objdiff.json and both sides differ only in the leading
directory.
"""

import argparse
import concurrent.futures
import hashlib
import os
import pathlib
import re
import shutil
import subprocess
import sys

import yaml
from elftools.elf.elffile import ELFFile

try:
    from source_quality import classify
except ImportError:  # imported as tools.scripts.gen_expected by unit tests
    from tools.scripts.source_quality import classify

ROOT = pathlib.Path(__file__).resolve().parents[2]
VERSION = __import__("os").environ.get("PE_VERSION", "USA")
SRC = "src"                                       # JP builds the same tree with VERSION_JP
# Where the executable is loaded. Anything the disassembler names below this
# cannot be a pointer into the image, so it must have been a plain constant.
VRAM_START = 0x80010000

MAP_PLACEMENT = re.compile(
    r"^\s(\.[\w.]+)\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(build/\S+\.o)$", re.MULTILINE
)

# gcc litters every object with bookkeeping labels that never appear in a
# disassembly; naming them would only teach splat bogus symbols. The
# .NON_MATCHING aliases are asm-differ's, declared by include/macro.inc at the
# same address as the symbol they shadow.
GCC_LOCAL = re.compile(
    r"(?:^(?:LM\d+|\$L|__gnu_compiled|gcc2_compiled|_MACRO_INC_GUARD))"
    r"|(?:\.NON_MATCHING$)"
)

# A name splat would have invented anyway. When the C gives the same address a
# real name, the invented spelling in a committed symbol file must not win.
GENERIC_NAME = re.compile(r"^(?:func|D|jtbl|jpt|B|R|rodata|dtail)_[0-9A-Fa-f]+$")

SYMBOL_LINE = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*0x([0-9A-Fa-f]+)\s*;(.*)$")

TEXT_TYPES = ("c", "asm", "hasm")
SECTION_TYPES = {".rodata": ".rodata", ".data": ".data", ".sdata": ".sdata"}


def parse_map_placement(text):
    """Objects the map places, in link order: {object: {section: (addr, size)}}."""
    out = {}
    for section, addr, size, obj in MAP_PLACEMENT.findall(text):
        out.setdefault(obj, {})[section] = (int(addr, 16), int(size, 16))
    return out


class Module:
    """One linked binary: the main executable or one overlay."""

    def __init__(self, name, config, map_path, build_prefix, work):
        self.name = name
        self.config = config
        self.map_path = map_path
        self.build_prefix = build_prefix  # e.g. build/USA/ or build/USA/overlays/X/
        self.work = work  # expected/work/<name>

    @property
    def src_lead(self):
        return SRC + "/main/" if self.name == "main" else SRC + "/overlays/%s/" % self.name

    def unit_name(self, source):
        """The manifest subsegment name of a C source path (src/...c).

        A shared overlay library unit lives outside the overlay's own
        directory and is named relative to it (`../room_lib/<unit>`).
        """
        return os.path.relpath(source, self.src_lead).removesuffix(".c")

    def unit_object(self, name):
        """The base object a manifest C subsegment compiles to."""
        return ROOT / os.path.normpath(
            self.build_prefix + self.src_lead + name + ".c.o")


def modules(only, overlays):
    out = []
    if only in (None, "main"):
        out.append(main_module())
    if only in (None, "overlays"):
        for cfg in sorted((ROOT / "configs" / VERSION / "overlays").glob("*.yaml")):
            name = cfg.stem
            if overlays and name not in overlays:
                continue
            if name in os.environ.get("PE_SKIP_OVERLAYS", "").split(","):
                continue          # a module that does not reproduce its retail binary
            out.append(
                Module(
                    name,
                    cfg,
                    ROOT / "build" / VERSION / "overlays" / name / ("%s.map" % name),
                    "build/%s/overlays/%s/" % (VERSION, name),
                    "expected/work/overlays/%s" % name,
                )
            )
    return out


def main_module():
    return Module(
        "main",
        ROOT / "configs" / VERSION / "main.yaml",
        ROOT / "build" / VERSION / "main.map",
        "build/%s/" % VERSION,
        "expected/work/main",
    )


def subsegment_slices(config):
    """Retail vram for each named subsegment slice: {name: {section: vram}}.

    The manifest's offsets are file offsets; each code segment maps them to
    vram by one affine shift. This is the retail truth the whole pass leans
    on - it never consults the current build's layout, which may have drifted
    while a unit is mid-decompilation.
    """
    slices = {}
    spans = []
    for segment in config.get("segments", []):
        if not isinstance(segment, dict) or "vram" not in segment:
            continue
        base = segment["vram"] - segment["start"]
        rows = [s for s in segment.get("subsegments", []) if isinstance(s, list)]
        for row in rows:
            if len(row) < 3:
                continue
            offset, kind, name = row[0], row[1], row[2]
            if kind in TEXT_TYPES:
                slices.setdefault(name, {})[".text"] = base + offset
            elif kind in SECTION_TYPES:
                slices.setdefault(name, {})[SECTION_TYPES[kind]] = base + offset
        if rows:
            spans.append((segment["vram"], base + rows[-1][0]))
    return slices, spans


class SymbolTable:
    """Names at retail addresses, merged from every source with one rule set.

    Kept as one flat file for splat so that precedence lives here and not in
    however splat happens to merge multiple files.
    """

    def __init__(self):
        self.by_addr = {}  # addr -> (name, attrs)
        self.names = {}  # name -> addr

    def add(self, name, addr, attrs="", replace_generic=False,
            replace_existing=False):
        if GCC_LOCAL.search(name):
            return
        holder = self.by_addr.get(addr)
        if holder is not None:
            if replace_existing or (
                replace_generic and GENERIC_NAME.match(holder[0])
                and not GENERIC_NAME.match(name)
            ):
                del self.names[holder[0]]
            else:
                return
        if name in self.names:
            if not replace_existing:
                # The same name at two addresses would attach to whichever
                # one splat reads last; keep the first unless this is a
                # function recovered from the built object.
                return
            old_addr = self.names.pop(name)
            if self.by_addr.get(old_addr, (None,))[0] == name:
                del self.by_addr[old_addr]
        self.by_addr[addr] = (name, attrs)
        self.names[name] = addr

    def add_file(self, path):
        for line in path.read_text().splitlines():
            match = SYMBOL_LINE.match(line)
            if match:
                # splat reads only //-style trailers; a /* */ comment would
                # break its parser, so anything else is dropped.
                attrs = match.group(3).strip()
                if not attrs.startswith("//"):
                    attrs = ""
                self.add(match.group(1), int(match.group(2), 16), attrs)

    def without_range(self, spans):
        """A copy minus every symbol inside the given vram spans.

        An overlay loads over a slice of the main executable's address space,
        so a main symbol inside the overlay's window would mislabel the
        overlay's own code.
        """
        out = SymbolTable()
        for addr, (name, attrs) in self.by_addr.items():
            if any(lo <= addr < hi for lo, hi in spans):
                continue
            out.add(name, addr, attrs)
        return out

    def write(self, path):
        lines = [
            "// Generated by tools/scripts/gen_expected.py. Do not edit; do not commit."
        ]
        for addr in sorted(self.by_addr):
            name, attrs = self.by_addr[addr]
            suffix = " %s" % attrs if attrs else ""
            lines.append("%s = 0x%08X;%s" % (name, addr, suffix))
        path.write_text("\n".join(lines) + "\n")


def defined_symbols(obj_path):
    """(section, name, offset, type, size) for every defined symbol in one object."""
    out = []
    with obj_path.open("rb") as handle:
        elf = ELFFile(handle)
        table = elf.get_section_by_name(".symtab")
        if table is None:
            return out
        sections = {i: elf.get_section(i).name for i in range(elf.num_sections())}
        # The project links .text* in ELF section order with SUBALIGN(4).
        # Normalize function-section symbols to offsets within the retail TU.
        text_offsets = {}
        text_size = 0
        for index, section in enumerate(elf.iter_sections()):
            if section.name == ".text" or section.name.startswith(".text."):
                text_size = (text_size + 3) & ~3
                text_offsets[index] = text_size
                text_size += section["sh_size"]
        for symbol in table.iter_symbols():
            info = symbol["st_info"]
            if info["type"] not in ("STT_FUNC", "STT_OBJECT", "STT_NOTYPE"):
                continue
            shndx = symbol["st_shndx"]
            section = sections.get(shndx) if isinstance(shndx, int) else None
            offset = symbol["st_value"]
            if shndx in text_offsets:
                section = ".text"
                offset += text_offsets[shndx]
            if section and symbol.name:
                out.append(
                    (section, symbol.name, offset, info["type"],
                     symbol["st_size"])
                )
    return out


def harvest(module, config, table):
    """Place every name the base objects define at its retail address.

    The C is the only place most names exist. The address does not come from
    the build - a unit that does not yet match retail may have shifted its
    neighbours - but from the committed manifest slice the unit occupies.
    Within a unit the offsets of a later function are trusted; they are only
    wrong inside a unit that does not match yet, and that unit's report is
    the one place the error can surface.
    """
    slices, _ = subsegment_slices(config)
    options = config["options"]
    built = ROOT / options["build_path"] / (options["basename"] + (".exe" if module.name == "main" else ".bin"))
    retail_sha = config.get("sha1")
    complete = bool(retail_sha and built.exists() and
                    hashlib.sha1(built.read_bytes()).hexdigest() == retail_sha)
    counted = 0
    for name, sections in slices.items():
        if ".text" not in sections:
            continue
        obj = module.unit_object(name)
        if not obj.exists():
            continue
        for section, sym, offset, kind, size in defined_symbols(obj):
            vram = sections.get(section)
            if vram is None:
                continue
            # A generic name embeds its own address. When the computed retail
            # address disagrees, the unit's internal layout has drifted from
            # retail; placing the name would collide with the identical name
            # splat auto-invents at the real address and break assembly.
            generic = GENERIC_NAME.match(sym)
            if (generic and int(sym.rsplit("_", 1)[1], 16) != vram + offset
                    and not (complete and kind == "STT_FUNC")):
                continue
            notes = []
            if kind == "STT_FUNC" or section == ".text":
                notes.append("type:func")
            if size:
                notes.append("size:0x%X" % size)
            attrs = "// %s" % " ".join(notes) if notes else ""
            table.add(
                sym, vram + offset, attrs, replace_generic=True,
                replace_existing=(kind == "STT_FUNC"),
            )
            counted += 1
    return counted


def linker_symbols(table):
    """Names the linker binds to absolute retail addresses.

    undefined_syms_manual.txt holds the absolute addresses main still links
    (hardware, kernel), symbol_catalogue.main.txt the names nothing links
    against any more (kept for the disassembly), and undefined_addr_aliases
    is generated from splat's auto files; all carry retail addresses by
    construction, so both sides of a data reference can call the address by
    the same name.
    """
    for path in (ROOT / "linkers" / VERSION / "undefined_syms_manual.txt",
                 ROOT / "configs" / VERSION / "symbol_catalogue.main.txt",
                 ROOT / "linkers" / VERSION / "undefined_addr_aliases.main.txt"):
        if path.exists():
            table.add_file(path)


def target_config(module, symbol_file):
    """The module's split config again, pointed at an empty source tree.

    src_path decides whether splat finds a C file for a subsegment. Aiming it
    somewhere empty is what makes splat emit every function as assembly
    instead of only the ones this tree has not decompiled yet.
    migrate_rodata_to_functions is on so a unit's constants travel with it the
    way they sit inside the compiled C object; left off they would land in no
    unit at all.
    """
    config = yaml.safe_load(module.config.read_text())
    options = config["options"]
    work = module.work
    options["base_path"] = str(ROOT)
    options["asm_path"] = "%s/%s" % (work, options["asm_path"])
    options["src_path"] = "%s/src" % work
    options["build_path"] = "%s/build" % work
    options["ld_script_path"] = "%s/generated.ld" % work
    for key in ("undefined_syms_auto_path", "undefined_funcs_auto_path"):
        if key in options:
            options[key] = "%s/%s" % (work, pathlib.Path(options[key]).name)
    options["migrate_rodata_to_functions"] = True
    options["make_full_disasm_for_code"] = True
    options["disassemble_all"] = True
    options["symbol_addrs_path"] = [str(symbol_file.relative_to(ROOT))]
    return yaml.safe_dump(config, sort_keys=False)


def merge_c_function_splits(text, asm_root, unit, functions):
    """Collect every retail function in a C object, in object text order.

    Splat emits later functions in a multi-function C unit under
    nonmatchings/<unit>/ even though the base build has just one object.
    """
    present = set(re.findall(r"^\s*glabel (\w+)$", text, re.MULTILINE))
    for _offset, name in sorted(functions):
        if name in present:
            continue
        split = asm_root / "nonmatchings" / unit / (name + ".s")
        if split.exists():
            text += "\n" + split.read_text()
            present.add(name)
    return text


DIFFER_ALIAS = re.compile(r"^nonmatching\s.*$\n?", re.MULTILINE)
CODE_LABEL = re.compile(
    r"^\s*(glabel|alabel|endlabel|dlabel|enddlabel) ([\w.$]+)$", re.MULTILINE
)


def strip_differ_aliases(text):
    """Remove the `nonmatching` lines splat writes above each function.

    The macro declares a second symbol at the function's own address for
    asm-differ's benefit. A compiled C object never has one, so leaving them
    in gives objdiff two target symbols competing for one base symbol, and it
    refuses to score the unit at all.
    """
    return DIFFER_ALIAS.sub("", text)


def retype_data_in_text(text, kinds):
    """Relabel blocks the base does not type as functions but splat does.

    A hand-written word table can sit inside .text. gcc leaves it untyped or
    types it as an object; splat writes glabel, which types it as a function.
    objdiff keeps functions and data in separate ledgers and cannot pair one
    against the other, so a single such symbol makes the unit unscorable.
    Only the symbol's type changes - the words assemble byte for byte the same.
    """

    def relabel(match):
        macro, name = match.groups()
        kind = kinds.get(name)
        if kind is None:
            return match.group(0)
        opener = macro in ("glabel", "alabel", "dlabel")
        if kind == "STT_OBJECT":
            return "%s %s" % ("dlabel" if opener else "enddlabel", name)
        # Untyped in the base, so emit the label with no .type and - because
        # gcc leaves these at size zero while enddlabel would measure them -
        # no .size either; a sized symbol pairing a sizeless one is the one
        # shape objdiff refuses to diff at all.
        return ".global %s\n%s:" % (name, name) if opener else ""

    return CODE_LABEL.sub(relabel, text)


def normalize_c_function_labels(text, valid_names, data_names=()):
    """Type only compiler-emitted C functions as functions in a C unit.

    Splat may infer an extra function at an internal branch target or inherit
    a stale symbol-file annotation. Keep such names usable for relocations,
    but make them plain labels. Rebuilding the end markers around the valid
    labels prevents an internal guess from truncating the preceding function.
    Known data labels still end that function, keeping padding out of code
    credit. This changes ELF metadata only, never retail instructions or data.
    """
    out = []
    current = None
    for line in text.splitlines():
        # retype_data_in_text runs first and may turn a data opener into
        # either dlabel or a bare label. Neither belongs to the preceding
        # function, even though both still occupy bytes in .text.
        stripped = line.strip()
        data_name = stripped[:-1] if stripped.endswith(":") else None
        if stripped.startswith("dlabel "):
            data_name = stripped.split()[1]
        if current is not None and data_name in data_names:
            out.append("endlabel %s" % current)
            current = None
        match = CODE_LABEL.fullmatch(line)
        if match:
            macro, name = match.groups()
            if macro in ("glabel", "alabel"):
                if name in valid_names:
                    if current is not None:
                        out.append("endlabel %s" % current)
                    current = name
                    out.append("glabel %s" % name)
                else:
                    out.extend((".global %s" % name, "%s:" % name))
            elif macro == "endlabel":
                continue
            else:
                out.append(line)
            continue
        if current is not None and line.startswith(".section") and ".text" not in line:
            out.append("endlabel %s" % current)
            current = None
        out.append(line)
    if current is not None:
        out.append("endlabel %s" % current)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def normalize_c_jump_table_relocations(text, unit_vram):
    """Relocate literal jump-table pointers to this unit's retail instructions.

    Splat can leave cross-segment tables as absolute words. GCC emits section
    relocations instead. Only addresses present in the retail disassembly are
    eligible; no instruction or table value comes from the compiled candidate.
    """
    instruction = re.compile(
        r"^\s*/\* [0-9A-Fa-f]+ ([0-9A-Fa-f]{8}) [0-9A-Fa-f]{8} \*/\s+[A-Za-z]"
    )
    addresses = set()
    section = None
    for line in text.splitlines():
        if line.startswith(".section"):
            section = line.split()[1].rstrip(",")
        match = instruction.match(line)
        if section == ".text" and match:
            addresses.add(int(match.group(1), 16))
    out = []
    table = False
    for line in text.splitlines():
        if line.startswith(".section"):
            section = line.split()[1].rstrip(",")
            table = False
        if line.startswith("dlabel "):
            table = section == ".rodata" and line.split()[1].startswith(("jtbl_", "jpt_"))
        match = re.search(r"\.word (0x[0-9A-Fa-f]+)\b", line) if table else None
        if match and int(match.group(1), 16) in addresses:
            offset = int(match.group(1), 16) - unit_vram
            line = line[:match.start(1)] + (".text + 0x%X" % offset) + line[match.end(1):]
        if line.startswith("enddlabel "):
            table = False
        out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def restore_c_function_names(text, functions, unit_vram):
    """Restore names lost by splat when independently linked fragments overlap.

    Addresses come from the manifest and compiler symbol offsets, as in
    harvest(). Only labels are added; instruction lines remain retail input.
    """
    present = set(re.findall(r"^\s*(?:glabel|alabel) (\w+)$", text, re.MULTILINE))
    missing = {unit_vram + offset: name for offset, name in functions
               if name not in present}
    out = []
    in_text = False
    for line in text.splitlines():
        if line.startswith(".section"):
            in_text = bool(re.match(r"\.section\s+\.text(?:\s|,|$)", line))
        match = re.match(r"^\s*/\*\s+[0-9A-Fa-f]+\s+([0-9A-Fa-f]{8})\s+", line)
        if in_text and match:
            name = missing.pop(int(match.group(1), 16), None)
            if name is not None:
                out.append("glabel %s" % name)
        out.append(line)
    if missing:
        raise ValueError("No retail instruction at C function address: " +
                         ", ".join("%s@0x%X" % (name, address)
                                   for address, name in sorted(missing.items())))
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


AUTO_SYMBOL = re.compile(r"^(D_[0-9A-Fa-f]+) = 0x([0-9A-Fa-f]+);", re.MULTILINE)
HILO = re.compile(r"%(hi|lo)\((D_[0-9A-Fa-f]+)\)")


def invented_constants(auto_syms):
    """Resolve low-address auto symbols to fixed numeric operands.

    These include both scalar constants and real fixed addresses such as
    scratchpad RAM and MMIO. Being below executable VRAM does not prove that
    a value is not a pointer. This normalization removes synthetic relocations
    while preserving instruction operands; it does not classify code or data
    or establish the original source's use of symbols versus literals.
    """
    return {
        name: int(value, 16)
        for name, value in AUTO_SYMBOL.findall(auto_syms)
        if int(value, 16) < VRAM_START
    }


def halves(value):
    """The lui/addiu pair for a constant, the way the assembler splits one."""
    low = value & 0xFFFF
    if low >= 0x8000:
        low -= 0x10000
    return (value - low) >> 16, low


def inline_constant_pairs(text, constants):
    def replace(match):
        part, name = match.groups()
        if name not in constants:
            return match.group(0)
        high, low = halves(constants[name])
        return "0x%X" % high if part == "hi" else "%d" % low

    return HILO.sub(replace, text)


def literal_text_words(obj_path):
    """Unrelocated words, used only to recognize literal address operands."""
    with obj_path.open("rb") as handle:
        elf = ELFFile(handle)
        sections = list(elf.iter_sections())
        text_index = next((i for i, section in enumerate(sections)
                           if section.name == ".text"), None)
        if text_index is None:
            return {}
        relocated = set()
        for section in sections:
            if section["sh_type"] in ("SHT_REL", "SHT_RELA") and section["sh_info"] == text_index:
                relocated.update(relocation["r_offset"] for relocation in section.iter_relocations())
        data = sections[text_index].data()
        order = "little" if elf.little_endian else "big"
        return {offset: int.from_bytes(data[offset:offset + 4], order)
                for offset in range(0, len(data) - 3, 4) if offset not in relocated}


def normalize_literal_address_operands(text, unit_vram, literal_words):
    """Remove invented HI/LO relocations where C uses the same literal word.

    The retail disassembler invents symbols for addresses even when source
    uses a fixed numeric address. Borrow only that representation choice:
    the emitted immediate comes from the retail instruction, and requires
    its entire word to equal an unrelocated base word at the same offset.
    No instruction bytes, labels, or mismatching operands are replaced.
    """
    instruction = re.compile(r"^\s*/\*\s+[0-9A-Fa-f]+\s+([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]{8})\s+\*/")
    operand = re.compile(r"%(hi|lo)\([^()]+\)")
    output = []
    for line in text.splitlines():
        match = instruction.match(line)
        if match:
            offset = int(match[1], 16) - unit_vram
            word = int.from_bytes(bytes.fromhex(match[2]), "little")
            if literal_words.get(offset) == word:
                opcode = word >> 26
                def replace(part):
                    half = part[1]
                    if half == "hi" and opcode == 15:
                        return "0x%X" % (word & 65535)
                    if half == "lo" and opcode in (8, 9, 12, 13, 14, 32, 33, 35, 36, 37, 40, 41, 43):
                        immediate = word & 65535
                        if opcode not in (12, 13, 14) and immediate >= 32768:
                            immediate -= 65536
                        return str(immediate)
                    return part[0]
                line = operand.sub(replace, line)
        output.append(line)
    return "\n".join(output) + ("\n" if text.endswith("\n") else "")


def base_text_types(placement):
    """{symbol: ELF type} for base .text symbols that are not plain functions."""
    kinds = {}
    for obj in placement:
        path = ROOT / obj
        if not path.exists():
            continue
        for section, sym, _offset, kind, _size in defined_symbols(path):
            if section == ".text" and kind != "STT_FUNC":
                kinds[sym] = kind
    return kinds


def run(cmd, **kwargs):
    done = subprocess.run(
        cmd, cwd=ROOT, capture_output=True, text=True, errors="replace", **kwargs
    )
    if done.returncode != 0:
        sys.stderr.write(done.stdout + done.stderr)
        raise SystemExit("failed: %s" % " ".join(str(c) for c in cmd))
    return done.stdout


def object_section_bytes(path):
    """Allocated program bytes, excluding BSS and ELF ABI/debug metadata."""
    total = 0
    with path.open("rb") as handle:
        elf = ELFFile(handle)
        for section in elf.iter_sections():
            if section["sh_type"] == "SHT_PROGBITS" and section["sh_flags"] & 2:
                total += section["sh_size"]
    return total


def configured_kind_bytes(config, kinds):
    """File bytes of the subsegments whose type is in KINDS."""
    total = 0
    for segment in config.get("segments", []):
        if not isinstance(segment, dict):
            continue
        rows = []
        for row in segment.get("subsegments", []):
            if isinstance(row, dict):
                rows.append((row["start"], row.get("type")))
            elif isinstance(row, list):
                rows.append((row[0], row[1] if len(row) > 1 else None))
        for row, following in zip(rows, rows[1:]):
            if row[1] in kinds:
                total += following[0] - row[0]
    return total


def configured_pad_bytes(config):
    """Bytes deliberately classified as padding rather than object content."""
    return configured_kind_bytes(config, ("pad",))


def inline_bss_bytes(config):
    """Zero bytes of a C unit's .bss/.sbss placed inside the file image.

    Main's BSS lies inside the PS-X EXE image, so a unit's .bss subsegment
    followed by another subsegment spans file bytes the objects (NOBITS on
    both sides) do not count."""
    return configured_kind_bytes(config, (".bss", ".sbss"))


def check_coverage(jobs, binary, padding=0):
    """The units together must account for every loaded byte of the binary.

    objdiff happily reports on a unit list that quietly lost a function - it
    only scores what it is given. The retail file's size is ground truth: the
    bytes of every unit, taken together, must equal the file exactly (the
    PS-EXE header is itself a unit, and bss carries no bytes). A shortfall
    means a unit's disassembly is missing something; an excess means something
    was counted twice.
    """
    total = sum(object_section_bytes(obj) for _, obj in jobs) + padding
    want = binary.stat().st_size
    return total, want


def committed_symbol_files(config):
    """symbol_addrs_path as a list; splat accepts a bare string too."""
    paths = config["options"].get("symbol_addrs_path", [])
    return [paths] if isinstance(paths, str) else list(paths)


def module_symbols(module, config, shared):
    """The symbol file this module's disassembly runs with."""
    table = SymbolTable()
    for path in committed_symbol_files(config):
        table.add_file(ROOT / path)
    harvested = harvest(module, config, table)
    if module.name == "main":
        linker_symbols(table)
        _slices, spans = subsegment_slices(config)
        shared["main"] = table
        shared["main_spans"] = spans
    else:
        _slices, spans = subsegment_slices(config)
        outside = shared["main"].without_range(spans)
        for addr, (name, attrs) in outside.by_addr.items():
            table.add(name, addr, attrs)
    return table, harvested


def process_module(module, shared, assembler, workers):
    map_text = module.map_path.read_text()
    placement = parse_map_placement(map_text)
    prefix = module.build_prefix
    relatives = []
    seen = set()
    for obj in placement:
        if obj.startswith(prefix) and obj not in seen:
            seen.add(obj)
            relatives.append(obj[len(prefix):])

    work = ROOT / module.work
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    (work / "src").mkdir()

    base_config = yaml.safe_load(module.config.read_text())
    slices, _spans = subsegment_slices(base_config)
    table, harvested = module_symbols(module, base_config, shared)
    symbol_file = work / "symbols.txt"
    table.write(symbol_file)

    config_path = work / "splat.yaml"
    config_path.write_text(target_config(module, symbol_file))
    run([sys.executable, "-m", "splat", "split", str(config_path.relative_to(ROOT))])

    asm_lead = base_config["options"]["asm_path"]  # e.g. asm/USA/main
    asm_root = work / asm_lead

    # The data blobs hold no code and were never decompiled: both sides
    # assemble the same bytes from the same file. `make split` post-processes
    # the tree's copy (collapse_zero_data) and this pass does not, so leaving
    # them separate makes two spellings of one thing and nothing pairs.
    blobs = 0
    for source in (work / "asm").rglob("*.s"):
        original = ROOT / source.relative_to(work)
        if original.exists():
            shutil.copyfile(original, source)
            blobs += 1

    kinds = base_text_types(placement)
    constants = {}
    for auto in work.glob("undefined_syms_auto*.txt"):
        constants.update(invented_constants(auto.read_text()))

    jobs = []
    missing = []
    for relative in relatives:
        source_kind = None
        valid_functions = None
        unit_kinds = kinds
        if relative.startswith(SRC + "/"):
            # A unit built from C is <name>.c.o; the disassembly is <name>.s.
            unit = module.unit_name(relative.removesuffix(".o"))
            source = asm_root / ("%s.s" % unit)
            base_obj = ROOT / (prefix + relative)
            source_kind = classify(ROOT / relative.removesuffix(".o"))
            functions = [
                (_offset, name)
                for section, name, _offset, kind, _size in defined_symbols(base_obj)
                if section == ".text" and kind == "STT_FUNC"
            ]
            valid_functions = {name for _offset, name in functions}
            if not source.exists() and not functions:
                # A data-only unit (listed only as a .data subsegment) gets
                # no code disassembly, just splat's data file, which splat
                # writes with the leading `../` of a shared unit dropped.
                data = asm_root / ("%s.data.s" % unit.removeprefix("../"))
                if data.exists():
                    source.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(data, source)
            text = merge_c_function_splits(source.read_text(), asm_root, unit,
                                           functions)
            rodata = asm_root / "data" / ("%s.rodata.s" % unit)
            if rodata.exists() and ".section .rodata" not in text:
                text += "\n" + rodata.read_text()
            source.write_text(text)
            unit_kinds = {
                name: kind
                for section, name, _offset, kind, _size in defined_symbols(base_obj)
                if section == ".text" and kind != "STT_FUNC"
                and name not in valid_functions
            }
            fresh = True
        else:
            source = work / relative.removesuffix(".o")
            # Copied from the tree above; splat regenerated the rest.
            fresh = not (ROOT / relative.removesuffix(".o")).exists()
        obj = ROOT / "expected" / prefix.rstrip("/") / relative
        if not source.exists():
            missing.append(str(source.relative_to(ROOT)))
            continue
        if fresh and source.suffix == ".s":
            text = strip_differ_aliases(source.read_text())
            text = retype_data_in_text(text, unit_kinds)
            if valid_functions:
                text = restore_c_function_names(text, functions, slices[unit][".text"])
                text = normalize_c_function_labels(text, valid_functions, unit_kinds)
                text = normalize_c_jump_table_relocations(text, slices[unit][".text"])
                if source_kind == "semantic_c":
                    text = normalize_literal_address_operands(
                        text, slices[unit][".text"], literal_text_words(base_obj))
            source.write_text(inline_constant_pairs(text, constants))
        jobs.append((source, obj))

    if missing:
        for name in missing:
            sys.stderr.write("no disassembly for %s\n" % name)
        raise SystemExit(
            "%s: %d unit(s) have no disassembly" % (module.name, len(missing))
        )

    def assemble(job):
        source, obj = job
        obj.parent.mkdir(parents=True, exist_ok=True)
        return run(
            [
                assembler,
                "-EL",
                "-G0",
                "-mips4",
                "-32",
                "-no-pad-sections",
                "-Iinclude",
                "-I%s" % asm_root.relative_to(ROOT),
                "-o",
                str(obj.relative_to(ROOT)),
                str(source.relative_to(ROOT)),
            ]
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(assemble, jobs))

    binary = ROOT / base_config["options"]["target_path"]
    total, want = check_coverage(
        jobs, binary, configured_pad_bytes(base_config) + inline_bss_bytes(base_config))
    status = "ok" if total == want else "off by 0x%X bytes" % abs(want - total)
    print(
        "%s: %d units (%d from the tree, %d names from the base), 0x%X of 0x%X bytes [%s]"
        % (module.name, len(jobs), blobs, harvested, total, want, status)
    )
    return total == want


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["main", "overlays"])
    parser.add_argument("--overlay", action="append", default=[],
                        help="limit to named overlay(s); repeatable")
    parser.add_argument("--as", dest="assembler", default="mipsel-none-elf-as")
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--keep-work", action="store_true",
                        help="keep expected/work for debugging")
    args = parser.parse_args(argv)

    wanted = modules(args.only, set(args.overlay))
    ready = [m for m in wanted if m.map_path.exists()]
    for module in wanted:
        if module not in ready:
            sys.stderr.write(
                "%s: no map at %s - build it first\n" % (module.name, module.map_path)
            )
    if not ready:
        raise SystemExit("nothing to do: no module has been built")

    # The overlays' symbol windows are carved out of the main table, so the
    # main harvest always runs even when only overlays are processed.
    shared = {}
    if not any(m.name == "main" for m in ready):
        module = main_module()
        config = yaml.safe_load(module.config.read_text())
        table = SymbolTable()
        for path in committed_symbol_files(config):
            table.add_file(ROOT / path)
        harvest(module, config, table)
        linker_symbols(table)
        shared["main"] = table

    ok = True
    for module in ready:
        ok = process_module(module, shared, args.assembler, args.jobs) and ok
        if not args.keep_work:
            shutil.rmtree(ROOT / module.work, ignore_errors=True)

    if len(ready) != len(wanted):
        raise SystemExit(
            "%d module(s) skipped for lack of a build" % (len(wanted) - len(ready))
        )
    if not ok:
        raise SystemExit(
            "coverage: at least one module does not account for every byte "
            "of its binary"
        )
    print("coverage: every module accounts for every byte of its binary")
    return 0


if __name__ == "__main__":
    sys.exit(main())
