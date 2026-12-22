#!/usr/bin/env python3
"""Write objdiff.json: one unit per object a linker actually consumes.

Every object goes in - decomp.dev requires a report to account for every
function in the game so that projects on the site are measured the same way.
Sony's library code and the game's own code are separated with progress
categories rather than by dropping anything, and the overlays are reported
alongside the main executable because two thirds of the game's code lives in
them.

The unit list comes from the linker maps rather than from a glob over src/,
because the two disagree in both directions: the maps also carry the
assembled data blobs, and a stray .c no manifest references would be counted
as work that does not exist.

A unit that exists only as splat-generated assembly has no source of its own,
so it gets no base object: its functions count toward the total and match
nothing, which is the truth. Giving it the tree's own assembly as a base
would score original bytes against original bytes and report decompilation
that never happened.

Paths under expected/build/USA mirror build/USA exactly, so each unit's path
appears once with two prefixes.
"""

import argparse
import hashlib
import json
import pathlib
import re

import yaml

try:
    import psyq_provenance
    from source_quality import classify
except ImportError:  # imported as tools.scripts.objdiff_config by unit tests
    from tools.scripts import psyq_provenance
    from tools.scripts.source_quality import classify

ROOT = pathlib.Path(__file__).resolve().parents[2]
VERSION = __import__("os").environ.get("PE_VERSION", "USA")
SRC = "src"                                       # JP builds the same tree with VERSION_JP

SCHEMA = "https://raw.githubusercontent.com/encounter/objdiff/main/config.schema.json"

MAP_PLACEMENT = re.compile(
    r"^\s(\.[\w.]+)\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(build/\S+\.o)$", re.MULTILINE
)

CATEGORIES = [
    {"id": "main-game", "name": "Main executable: game code"},
    {"id": "main-psyq", "name": "Main executable: PsyQ libraries"},
    {"id": "rooms", "name": "Room overlays"},
    {"id": "scenes", "name": "Battle scene overlays"},
    {"id": "system", "name": "System overlays"},
]


def linked_objects(map_text):
    """Objects the map places, in link order, with whether they carry code."""
    seen = {}
    for section, address, size, obj in MAP_PLACEMENT.findall(map_text):
        entry = seen.setdefault(obj, {"code": False, "text_ranges": []})
        if (section == ".text" or section.startswith(".text.")) and int(size, 16) > 0:
            entry["code"] = True
            entry["text_ranges"].append((int(address, 16), int(size, 16)))
    return seen


def overlay_category(name):
    if name.startswith("room_"):
        return "rooms"
    if name.startswith("scene_"):
        return "scenes"
    return "system"


def main_category(relative):
    """Fallback for explicitly organized SDK units without signature evidence.

    module_units first classifies linked text addresses using SDK provenance.
    Directory names alone cannot identify all remaining library code.
    """
    return "main-psyq" if "/psyq/" in relative else "main-game"


def sha1(path):
    return hashlib.sha1(path.read_bytes()).hexdigest()


def module_verified(config):
    """Whether this module's build currently reproduces the retail binary.

    `complete` is a claim, so it is only made when the bytes back it up: the
    module's built binary hashes to the value the manifest records for the
    retail original.
    """
    want = config.get("sha1")
    options = config["options"]
    if "overlays/" in options["build_path"]:
        built = ROOT / options["build_path"] / ("%s.bin" % options["basename"])
    else:
        built = ROOT / options["build_path"] / ("%s.exe" % options["basename"])
    return bool(want) and built.exists() and sha1(built) == want


def unit(relative, build_prefix, name, category, source, complete,
         source_kind=None):
    entry = {
        "name": name,
        "target_path": "expected/%s%s" % (build_prefix, relative),
        "metadata": {"progress_categories": [category]},
    }
    if source is not None:
        entry["metadata"]["source_path"] = source
        entry["metadata"]["source_kind"] = source_kind
        # Semantic progress requires both a C implementation and proof that
        # its complete linked module matches retail. `original_asm` is code
        # whose original was assembler source, not C: the BIOS-call
        # trampolines (PSYQ_BIOS_TRAMPOLINE / PSYQ_BIOS_SYSCALL), the PSY-Q
        # assembler objects reproduced with PSYQ_ASM_FUNCTION (provenance in
        # psyq_provenance.json, or original_asm_evidence.json in overlays),
        # and the game routines reproduced with GAME_ASM_FUNCTION, listed in
        # configs/USA/original_asm_evidence.json (see
        # docs/ASM_AND_GTE_POLICY.md for the per-function evidence). There is
        # no C to recover, so a byte-matching reproduction is as done as the
        # function gets and is credited complete on decomp.dev. Text-resident
        # data still receives neither a base nor the override, which would
        # wrongly credit its .text.
        if complete and source_kind in ("semantic_c", "original_asm"):
            entry["metadata"]["complete"] = True
            entry["base_path"] = "%s%s" % (build_prefix, relative)
    return entry


def module_units(name, config_path, skip):
    config = yaml.safe_load(config_path.read_text())
    if name == "main":
        map_path = ROOT / "build" / VERSION / "main.map"
        build_prefix = "build/%s/" % VERSION
        src_lead = SRC + "/main/"
        asm_lead = "asm/%s/main/" % VERSION
        site_lead = "main/"
        category = main_category
    else:
        map_path = ROOT / "build" / VERSION / "overlays" / name / ("%s.map" % name)
        build_prefix = "build/%s/overlays/%s/" % (VERSION, name)
        src_lead = SRC + "/overlays/%s/" % name
        asm_lead = "asm/%s/overlays/%s/" % (VERSION, name)
        site_lead = "overlays/%s/" % name
        fixed = overlay_category(name)
        category = lambda _relative: fixed  # noqa: E731
    if not map_path.exists():
        return None

    complete = True if module_verified(config) else None
    units = []
    skipped = []
    sdk_evidence = psyq_provenance.load() if name == "main" else []
    for obj, info in linked_objects(map_path.read_text()).items():
        if not obj.startswith(build_prefix):
            continue
        relative = obj[len(build_prefix):]
        if relative.startswith(SRC + "/"):
            # A shared overlay library unit (src/overlays/room_lib/) is
            # compiled into each overlay that links it; the site keeps the
            # overlay prefix so every instance is its own unit.
            lead = src_lead if relative.startswith(src_lead) else SRC + "/overlays/"
            site = site_lead + relative[len(lead):].removesuffix(".c.o")
            source = relative.removesuffix(".o")
            source_kind = classify(ROOT / source)
            entry = unit(relative, build_prefix, site, category(relative), source,
                         complete, source_kind)
        elif info["code"]:
            # Original code still spelled as assembly: report it, match nothing.
            site = site_lead + relative[len(asm_lead):].removesuffix(".s.o")
            entry = unit(relative, build_prefix, site, category(relative), None,
                         None)
        else:
            # A data blob: both sides assemble the same bytes from the same
            # file, and the data measures should say whether they really do.
            site = site_lead + relative[len(asm_lead):].removesuffix(".s.o")
            entry = unit(relative, build_prefix, site, category(relative), None,
                         None)
            entry["base_path"] = "%s%s" % (build_prefix, relative)
            entry["metadata"]["source_kind"] = "data"
        if name == "main" and info["code"]:
            sdk_name = psyq_provenance.identity(info["text_ranges"], site, sdk_evidence)
            if sdk_name:
                entry["name"] = sdk_name
                entry["metadata"]["progress_categories"] = ["main-psyq"]
        if entry["name"] in skip or site in skip:
            skipped.append(entry["name"])
            continue
        units.append(entry)
    return units, skipped, bool(complete)


def config(units):
    return {
        "$schema": SCHEMA,
        "min_version": "3.6.1",
        "custom_make": "make",
        "custom_args": ["-j"],
        "build_target": False,
        "build_base": True,
        "options": {"combineTextSections": True},
        "watch_patterns": [
            SRC + "/**/*.c",
            SRC + "/**/*.h",
            "include/**/*.h",
            "asm/**/*.s",
            "configs/**/*.yaml",
            "configs/**/*.txt",
            "Makefile",
        ],
        "progress_categories": CATEGORIES,
        "units": units,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="objdiff.json")
    # objdiff refuses to score a whole unit when it cannot pair one symbol,
    # and the failure names no unit, so having somewhere to put one beats
    # rediscovering that under pressure.
    parser.add_argument("--skip", action="append", default=[],
                        help="unit objdiff cannot score; repeatable")
    args = parser.parse_args(argv)

    skip = set(args.skip)
    units = []
    all_skipped = []
    missing = []
    unverified = []
    names = ["main"] + sorted(
        cfg.stem for cfg in (ROOT / "configs" / VERSION / "overlays").glob("*.yaml")
    )
    names = [n for n in names if n not in __import__("os").environ.get("PE_SKIP_OVERLAYS", "").split(",")]
    for name in names:
        config_path = (
            ROOT / "configs" / VERSION / "main.yaml"
            if name == "main"
            else ROOT / "configs" / VERSION / "overlays" / ("%s.yaml" % name)
        )
        result = module_units(name, config_path, skip)
        if result is None:
            missing.append(name)
            continue
        module, skipped, verified = result
        units.extend(module)
        all_skipped.extend(skipped)
        if not verified:
            unverified.append(name)

    (ROOT / args.output).write_text(json.dumps(config(units), indent=2) + "\n")

    counts = {}
    for entry in units:
        for cat in entry["metadata"]["progress_categories"]:
            counts[cat] = counts.get(cat, 0) + 1
    print(
        "%s: %d units (%s)"
        % (
            args.output,
            len(units),
            ", ".join("%s %d" % kv for kv in sorted(counts.items())),
        )
    )
    # A report that quietly drops modules or units reads as though it covered
    # everything, so every omission is said out loud.
    if missing:
        print("  not built, absent from the report: %s" % ", ".join(missing))
    if all_skipped:
        print("  skipped, objdiff cannot pair their symbols: %s"
              % ", ".join(all_skipped))
    if unverified:
        print("  SHA mismatch, excluded from semantic progress: %s"
              % ", ".join(unverified))
    return 1 if missing or unverified or all_skipped else 0


if __name__ == "__main__":
    raise SystemExit(main())
