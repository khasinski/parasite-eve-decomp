#!/usr/bin/env python3
"""Compile every JP C unit and compare it with the recorded object code.

The JP executable and overlays were matched byte for byte against SLPS-012.30,
but the JP retail files are not available to CI. The JP target compiles the
same sources as USA with VERSION_JP defined, so an edit meant for USA can
change JP unnoticed. configs/JP/object_fingerprints.txt records a hash of what
each unit of the matching build contributes to the link: section contents,
relocations with their symbol names, and defined global symbols. It is a
regression check, not a proof of a match; `make VERSION=JP check` with the
retail executable is.

Usage: jp_object_check.py [--jobs N] [--write]

--write records the current objects. Renaming a symbol changes the hashes
although the code is the same, so run `make VERSION=JP check` and
tools/scripts/jp_overlay_check.py --all before committing a new record.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import os
import pathlib
import subprocess
import sys
import tempfile

import yaml
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from elftools.elf.sections import SymbolTableSection

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs/JP"
RECORD = CONFIGS / "object_fingerprints.txt"
LINKED = (".text", ".rodata", ".data", ".sdata", ".sbss", ".bss", ".scommon")


def c_units(config: pathlib.Path) -> list[str]:
    """Repository paths of the C units a splat config lists, in order."""
    data = yaml.safe_load(config.read_text())
    source = data["options"]["src_path"]
    units: list[str] = []

    def visit(row):
        if isinstance(row, dict):
            if row.get("type") == "c":
                units.append(os.path.normpath(f"{source}/{row['name']}.c"))
            for child in row.get("subsegments") or []:
                visit(child)
        elif isinstance(row, list) and len(row) > 2 and row[1] == "c":
            units.append(os.path.normpath(f"{source}/{row[2]}.c"))

    for segment in data["segments"]:
        visit(segment)
    return units


def jobs() -> list[tuple[str, str]]:
    """(unit, overlay) pairs; the overlay is empty for the executable."""
    found = [(unit, "") for unit in c_units(CONFIGS / "main.yaml")]
    for config in sorted((CONFIGS / "overlays").glob("*.yaml")):
        found += [(unit, config.stem) for unit in c_units(config)]
    return list(dict.fromkeys(found))


def fingerprint(path: pathlib.Path) -> str:
    """Hash of the link input, independent of paths, debug info and symbol order."""
    lines = []
    with path.open("rb") as handle:
        elf = ELFFile(handle)
        names = [section.name for section in elf.iter_sections()]
        for section in elf.iter_sections():
            if isinstance(section, RelocationSection):
                if names[section["sh_info"]] not in LINKED:
                    continue
                symbols = elf.get_section(section["sh_link"])
                for reloc in section.iter_relocations():
                    symbol = symbols.get_symbol(reloc["r_info_sym"])
                    index = symbol["st_shndx"]
                    name = symbol.name or (names[index] if isinstance(index, int) else index)
                    lines.append(f"R {section.name} {reloc['r_offset']:x} "
                                 f"{reloc['r_info_type']} {name}")
            elif isinstance(section, SymbolTableSection):
                for symbol in section.iter_symbols():
                    index = symbol["st_shndx"]
                    if symbol["st_info"]["bind"] == "STB_LOCAL" or index == "SHN_UNDEF":
                        continue
                    place = names[index] if isinstance(index, int) else index
                    lines.append(f"S {symbol.name} {symbol['st_value']:x} {place}")
            elif section.name in LINKED and section["sh_size"]:
                data = b"" if section["sh_type"] == "SHT_NOBITS" else section.data()
                lines.append(f"D {section.name} {section['sh_size']:x} "
                             f"{hashlib.sha1(data).hexdigest()}")
    return hashlib.sha1("\n".join(sorted(lines)).encode()).hexdigest()


def compile_unit(unit: str, overlay: str, out: pathlib.Path) -> str:
    command = [str(ROOT / "tools/scripts/cc.sh"), unit, str(out)]
    if overlay:
        command.append(f"-DPE_OVERLAY={overlay}")
    result = subprocess.run(command, cwd=ROOT, env={**os.environ, "PE_VERSION": "JP"},
                            capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise RuntimeError(f"{unit} ({overlay or 'main'}) does not compile for JP:\n"
                           + result.stderr)
    return fingerprint(out)


def compare(recorded: dict[str, str], current: dict[str, str]) -> list[str]:
    problems = [f"changed: {key}" for key in sorted(recorded.keys() & current.keys())
                if recorded[key] != current[key]]
    problems += [f"not recorded: {key}" for key in sorted(current.keys() - recorded.keys())]
    problems += [f"no longer built: {key}" for key in sorted(recorded.keys() - current.keys())]
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    work = jobs()
    with tempfile.TemporaryDirectory() as directory, \
            concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        prints = pool.map(
            lambda item: compile_unit(*item[1], pathlib.Path(directory) / f"{item[0]}.o"),
            enumerate(work))
        current = {f"{overlay or 'main'} {unit}": value
                   for (unit, overlay), value in zip(work, prints)}
    if args.write:
        RECORD.write_text("".join(f"{value} {key}\n" for key, value in current.items()))
        print(f"recorded {len(current)} JP objects")
        return 0
    recorded = {key: value for value, key in
                (line.split(" ", 1) for line in RECORD.read_text().splitlines())}
    problems = compare(recorded, current)
    if problems:
        print("\n".join(problems))
        print(f"{len(problems)} JP objects differ from the recorded matching build.")
        return 1
    print(f"OK: {len(current)} JP objects match the recorded matching build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
