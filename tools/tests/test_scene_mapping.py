import hashlib
import pathlib
import re
import unittest

import yaml

from tools.scripts import source_quality
from tools.tests.csource import find_definition


ROOT = pathlib.Path(__file__).resolve().parents[2]


def placed(scene):
    """Full overlay name (scene_e02 -> scene_e02_chrysler)."""
    names = {path.stem for path in (ROOT / "configs/USA/overlays").glob(scene + "*.yaml")}
    if len(names) != 1:
        raise LookupError(f"{scene}: {sorted(names)}")
    return names.pop()


def normalized_rows(segment):
    return [[r["start"], r["type"], r.get("name")]
            if isinstance(r, dict) else r for r in segment["subsegments"]]


def function_entries(scene):
    """Sorted (vram, name) of every function symbol the scene config declares."""
    text = (ROOT / "configs/USA/overlays" / ("sym." + placed(scene) + ".txt")).read_text()
    return sorted((int(address, 16), name) for name, address in re.findall(
        r"^(\w+)\s*=\s*0x([0-9A-Fa-f]+);.*type:func", text, re.M))


def owning_row(rows, offset):
    """The subsegment row whose range contains `offset`."""
    owner = None
    for row in rows:
        if isinstance(row, list) and len(row) >= 2 and row[0] <= offset:
            owner = row
    return owner


def unit_path(scene, name):
    return (ROOT / "src/overlays" / placed(scene) / (name + ".c")).resolve()


class SceneFunctionRangeMixin:
    """Function entries are checked by address, not by unit or symbol name.

    Shared room_lib units and renames move functions between files; what must
    hold is that each retail entry is a whole C function in a semantic-C unit.
    """

    def assertCompleteCFunction(self, scene, rows, offset, size=None):
        vram = 0x8018EFE8
        entries = function_entries(scene)
        addresses = [address for address, _ in entries]
        self.assertIn(vram + offset, addresses, "no function symbol at entry")
        index = addresses.index(vram + offset)
        if size is not None:
            self.assertLess(index + 1, len(addresses))
            self.assertEqual(addresses[index + 1] - (vram + offset), size)
            for row in rows:
                self.assertFalse(offset < row[0] < offset + size,
                                 "a subsegment splits the function")
        row = owning_row(rows, offset)
        self.assertEqual(row[1], "c")
        self.assertEqual(source_quality.classify(unit_path(scene, row[2])),
                         "semantic_c")

    def assertTableOwnedBy(self, rows, table, size, function_offset):
        """A compiler jump table is .rodata of the unit defining its user."""
        first, last = owning_row(rows, table), owning_row(rows, table + size - 1)
        self.assertEqual(first, last, "jump table crosses a subsegment")
        self.assertEqual(first[1], ".rodata")
        self.assertEqual(first[2], owning_row(rows, function_offset)[2])


class SceneE01MappingTests(unittest.TestCase):
    def test_mapping_is_the_room_m269_grab_attack_unit(self):
        config = yaml.safe_load(
            (ROOT / "configs/USA/overlays/scene_e01_chrysler.yaml").read_text())
        segment = config["segments"][0]
        self.assertEqual(segment["vram"], 0x8018EFE8)
        self.assertEqual(config["sha1"], "af522483e6c8a6fee3a0c45f0484450e2cfefcf4")
        rows = normalized_rows(segment)
        self.assertEqual(rows[0][1], "rodatabin")
        self.assertEqual(rows[1], [0xC, ".rodata", "../room_lib/grab_attack"])
        self.assertEqual(rows[2], [0x70, "c", "../room_lib/grab_attack"])
        self.assertEqual(rows[3][:2], [0x31E0, "data"])
        self.assertTrue(
            (ROOT / "src/overlays/room_lib/grab_attack.c").is_file())
        room = yaml.safe_load(
            (ROOT / "configs/USA/overlays/room_m269_warehouse.yaml").read_text())
        room_rows = normalized_rows(room["segments"][0])
        self.assertEqual(room_rows[1:3], rows[1:3])

    def test_retail_jump_targets_and_epilogue(self):
        path = ROOT / "original/USA/overlays/scene_e01.bin"
        if not path.is_file():
            self.skipTest("local retail overlay required")
        data = path.read_bytes()
        self.assertEqual(hashlib.sha1(data).hexdigest(),
                         "af522483e6c8a6fee3a0c45f0484450e2cfefcf4")
        for offset in (0xB8, 0xD0):
            word = int.from_bytes(data[offset:offset + 4], "little")
            self.assertEqual(word >> 26, 2)
            self.assertEqual(0x80000000 | ((word & 0x3FFFFFF) << 2),
                             0x8018EFE8 + 0x140)
        self.assertEqual(data[0x5E0:0x5EC],
                         bytes.fromhex("3800bd270800e00300000000"))


class SceneE19MappingTests(SceneFunctionRangeMixin, unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load(
            (ROOT / "configs/USA/overlays/scene_e19_cruiser.yaml").read_text())
        self.segment = self.config["segments"][0]
        self.rows = {row[0]: row for row in normalized_rows(self.segment)}
        self.row_list = normalized_rows(self.segment)

    def test_header_is_loaded_before_directory_buffer(self):
        self.assertEqual(self.segment["vram"], 0x8018EFF0 - 8)
        # 1d55aca20 and 7cd7b3436 restored scene code the first extraction cut.
        self.assertEqual(self.config["sha1"],
                         "6b114d71ecf274e02267aa9ea10cb2126793d3af")

    def test_epilogues_are_not_separate_functions(self):
        for offset in (0xC2C, 0x19B0, 0x2554, 0x3144, 0x3578, 0x3B20):
            with self.subTest(offset=hex(offset)):
                self.assertNotIn(offset, self.rows)

    def test_dispatchers_and_notify_functions_have_real_entries(self):
        for offset, name in (
            (0x5BC, "RoomLib_StateDispatchVariant2_8018F5A4"),
            (0x12FC, "RoomLib_StateDispatchVariant2_801902E4"),
            (0xC34, "RoomLib_FxNotify"),
            (0x19B8, "RoomLib_FxNotify2"),
        ):
            with self.subTest(name=name):
                self.assertCompleteCFunction("scene_e19", self.row_list, offset)

    def test_handlers_have_complete_semantic_c_ranges(self):
        for offset, size, name in (
            (0x6EC, 1352, "RoomLib_HandlerD"),
            (0xF54, 156, "RoomLib_ResetSignalWithTargetGate"),
            (0x142C, 1420, "RoomLib_HandlerE"),
            (0x2940, 1148, "RoomLib_HandlerC"),
        ):
            with self.subTest(name=name):
                self.assertCompleteCFunction("scene_e19", self.row_list, offset, size)

    def test_retail_epilogues_restore_the_preceding_stack_frame(self):
        path = ROOT / self.config["options"]["target_path"]
        if not path.is_file():
            self.skipTest("local retail overlay required")
        data = path.read_bytes()
        self.assertEqual(hashlib.sha1(data).hexdigest(), self.config["sha1"])
        for offset in (0xC2C, 0x19B0, 0x2554, 0x3144, 0x3578, 0x3B20):
            with self.subTest(offset=hex(offset)):
                restore = int.from_bytes(data[offset - 4:offset], "little")
                self.assertEqual(restore >> 16, 0x27BD)  # addiu sp, sp, frame
                self.assertGreater(restore & 0xFFFF, 0)
                self.assertLess(restore & 0xFFFF, 0x8000)
                self.assertEqual(data[offset:offset + 8],
                                 bytes.fromhex("0800e00300000000"))


class SceneE02MappingTests(SceneFunctionRangeMixin, unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load(
            (ROOT / "configs/USA/overlays/scene_e02_chrysler.yaml").read_text())
        self.segment = self.config["segments"][0]
        self.rows = normalized_rows(self.segment)

    def test_mapping_and_named_source_entries(self):
        self.assertEqual(self.segment["vram"], 0x8018EFE8)
        for row in self.rows:
            if row[1] != "c":
                continue
            name = row[2]
            suffix = name.rsplit("_", 1)[-1]
            if len(suffix) == 8 and all(c in "0123456789ABCDEF" for c in suffix):
                with self.subTest(name=name):
                    self.assertEqual(int(suffix, 16), 0x8018EFE8 + row[0])

    def test_six_new_functions_own_their_complete_ranges(self):
        for offset, size, name in (
            (0x1A3C, 136, "RoomLib_StateDispatchVariant2_80190A24"),
            (0x1B6C, 1352, "RoomLib_HandlerD"),
            (0x23D4, 156, "RoomLib_ResetSignalWithTargetGate"),
            (0x277C, 136, "RoomLib_StateDispatchVariant2_80191764"),
            (0x28AC, 1420, "RoomLib_HandlerE"),
            (0x3DC0, 1148, "RoomLib_HandlerC"),
        ):
            with self.subTest(name=name):
                self.assertCompleteCFunction("scene_e02", self.rows, offset, size)

    def test_false_epilogues_are_merged(self):
        offsets = {r[0] for r in self.rows}
        for offset in (0x370, 0x20AC, 0x2E30, 0x39D4, 0x45C4, 0x49F8):
            self.assertNotIn(offset, offsets)

    def test_retail_epilogue_evidence(self):
        path = ROOT / self.config["options"]["target_path"]
        if not path.is_file():
            self.skipTest("local retail overlay required")
        data = path.read_bytes()
        self.assertEqual(hashlib.sha1(data).hexdigest(),
                         "2db8e96a07ced98b54cb73db9c9812b75abb0b52")
        for offset in (0x370, 0x20AC, 0x2E30, 0x39D4, 0x45C4, 0x49F8):
            with self.subTest(offset=hex(offset)):
                restore = int.from_bytes(data[offset - 4:offset], "little")
                self.assertEqual(restore >> 16, 0x27BD)
                self.assertTrue(0 < restore & 0xFFFF < 0x8000)
                self.assertEqual(data[offset:offset + 8],
                                 bytes.fromhex("0800e00300000000"))


class SceneE04E05MappingTests(SceneFunctionRangeMixin, unittest.TestCase):
    hashes = {
        "scene_e04": "a76bafa6af76abac5eeed95496ee3a60da57288a",
        "scene_e05": "52be1f4c5f030fb3143a2d036b478e4dae0ced77",
    }

    def test_complete_ranges_and_real_entry_names(self):
        for scene, digest in self.hashes.items():
            config = yaml.safe_load(
                (ROOT / "configs/USA/overlays" / (placed(scene) + ".yaml")).read_text())
            segment = config["segments"][0]
            self.assertEqual(config["sha1"], digest)
            self.assertEqual(segment["vram"], 0x8018EFE8)
            rows = normalized_rows(segment)
            self.assertEqual(rows[0][1], "rodatabin")
            ranges = {r[0]: (r, n[0]) for r, n in zip(rows, rows[1:])}
            self.assertNotIn(0x198, ranges)
            for offset, size, name in (
                (0x114, 140, "RoomLib_RegisterTablesAt3_8018F0FC"),
                (0x125C, 504, "RoomLib_DrawSixParticles_80190244"),
                (0x1530, 520, "RoomLib_UpdateDriftParticle_80190518"),
                (0x2BF8, 756, "RoomLib_RunSixteenPointState_80191BE0"),
            ):
                with self.subTest(scene=scene, name=name):
                    self.assertCompleteCFunction(scene, rows, offset, size)
            for row in rows:
                if len(row) < 3:
                    continue
                suffix = str(row[2]).rsplit("_", 1)[-1]
                if row[1] == "c" and len(suffix) == 8 and all(
                        c in "0123456789ABCDEF" for c in suffix):
                    self.assertEqual(int(suffix, 16), 0x8018EFE8 + row[0])

    def test_retail_jumps_and_distinct_empty_callbacks(self):
        for scene, digest in self.hashes.items():
            path = ROOT / "original/USA/overlays" / (scene + ".bin")
            if not path.is_file():
                self.skipTest("local retail overlays required")
            data = path.read_bytes()
            self.assertEqual(hashlib.sha1(data).hexdigest(), digest)
            for offset, target_offset in ((0x164, 0x170), (0x155C, 0x171C)):
                word = int.from_bytes(data[offset:offset + 4], "little")
                self.assertEqual(word >> 26, 2)
                target = 0x80000000 | ((word & 0x3FFFFFF) << 2)
                self.assertEqual(target, 0x8018EFE8 + target_offset)
            self.assertEqual(int.from_bytes(data[0x194:0x198], "little") >> 16,
                             0x27BD)
            for offset in (0x198, 0x200, 0x44C, 0x1090):
                self.assertEqual(int.from_bytes(data[offset:offset + 4], "little"),
                                 0x03E00008)
            for offset in (0x200, 0x44C, 0x1090):
                self.assertEqual(int.from_bytes(data[offset - 8:offset - 4], "little"),
                                 0x03E00008)


class SceneE09E10MappingTests(SceneFunctionRangeMixin, unittest.TestCase):
    hashes = {
        "scene_e09": "5bba719fc9e394d1df4d1e1de54646d150b84687",
        "scene_e10": "b1195c5d873cfdc45c0a7ea2e1c8b14e3cf1fd9b",
    }
    epilogues = (0x39C, 0x1724, 0x18D8, 0x2604, 0x3388, 0x3F2C, 0x4B1C, 0x4F50)

    def test_complete_c_ranges_and_real_entry_names(self):
        for scene, digest in self.hashes.items():
            config = yaml.safe_load(
                (ROOT / "configs/USA/overlays" / (placed(scene) + ".yaml")).read_text())
            segment = config["segments"][0]
            self.assertEqual(segment["vram"], 0x8018EFE8)
            self.assertEqual(config["sha1"], digest)
            rows = normalized_rows(segment)
            by_offset = {r[0]: (r, n[0]) for r, n in zip(rows, rows[1:])}
            for offset in self.epilogues:
                self.assertNotIn(offset, by_offset)
            for offset, size, name in (
                (0x172C, 436, "RoomLib_UpdateParticleMotion_80190714"),
                (0x1F94, 136, "RoomLib_StateDispatchVariant2_80190F7C"),
                (0x20C4, 1352, "RoomLib_HandlerD"),
                (0x292C, 156, "RoomLib_ResetSignalWithTargetGate"),
                (0x2CD4, 136, "RoomLib_StateDispatchVariant2_80191CBC"),
                (0x2E04, 1420, "RoomLib_HandlerE"),
                (0x4318, 1148, "RoomLib_HandlerC"),
            ):
                with self.subTest(scene=scene, name=name):
                    self.assertCompleteCFunction(scene, rows, offset, size)
            for row in rows:
                if row[1] != "c":
                    continue
                suffix = row[2].rsplit("_", 1)[-1]
                if len(suffix) == 8 and all(c in "0123456789ABCDEF" for c in suffix):
                    self.assertEqual(int(suffix, 16), segment["vram"] + row[0])
            # The timed fade at 0x8018FB88 is its own C function entry.
            self.assertCompleteCFunction(scene, rows, 0x8018FB88 - 0x8018EFE8)

    def test_each_retail_image_has_the_epilogue_evidence(self):
        for scene, digest in self.hashes.items():
            path = ROOT / "original/USA/overlays" / (scene + ".bin")
            if not path.is_file():
                self.skipTest("both local retail overlays required")
            data = path.read_bytes()
            self.assertEqual(hashlib.sha1(data).hexdigest(), digest)
            for offset in self.epilogues:
                with self.subTest(scene=scene, offset=hex(offset)):
                    restore = int.from_bytes(data[offset - 4:offset], "little")
                    self.assertEqual(restore >> 16, 0x27BD)
                    self.assertTrue(0 < restore & 0xFFFF < 0x8000)
                    self.assertEqual(data[offset:offset + 8],
                                     bytes.fromhex("0800e00300000000"))


class SceneArgumentParserTests(SceneFunctionRangeMixin, unittest.TestCase):
    layouts = {
        "scene_e02": ((92,220,352,356,460,564,580), (6064,9468,12224,15064)),
        "scene_e09": ((36,164,296,300,404,508,576), (7432,10836,13592,16432)),
        "scene_e10": ((36,164,296,300,404,508,576), (7432,10836,13592,16432)),
        "scene_e19": ((12,140,272,276,380,484,648), (816,4220,6976,9816)),
    }

    def test_complete_parsers_and_data_ownership(self):
        for scene, (tables, starts) in self.layouts.items():
            with self.subTest(scene=scene):
                config = yaml.safe_load(
                    (ROOT / "configs/USA/overlays" / (placed(scene) + ".yaml")).read_text())
                rows = normalized_rows(config["segments"][0])
                self.assertEqual(rows[0], [0, "rodatabin", scene + "_header"])
                # The four argument parsers (handlers D, E, B, C) are whole C
                # functions and own their switch tables; the pad word between
                # the E and B tables belongs to the same .rodata.
                for start, size, table, table_size in zip(
                        starts, (644, 632, 584, 584),
                        (tables[0], tables[1], tables[3], tables[4]),
                        (128, 132, 104, 104)):
                    self.assertCompleteCFunction(scene, rows, start, size)
                    self.assertTableOwnedBy(rows, table, table_size, start)
                self.assertTableOwnedBy(rows, tables[2], tables[3] - tables[2],
                                        starts[1])

    def test_e02_leaf_returns_belong_to_parser_switches(self):
        scene = "scene_e02"
        config = yaml.safe_load(
            (ROOT / "configs/USA/overlays/scene_e02_chrysler.yaml").read_text())
        offsets = {r[0] for r in normalized_rows(config["segments"][0])}
        path = ROOT / config["options"]["target_path"]
        if not path.is_file():
            self.skipTest("local retail overlay required")
        data = path.read_bytes()
        self.assertEqual(hashlib.sha1(data).hexdigest(), config["sha1"])
        for table, end, ret in (
                (0x5C, 0xDC, 0x1A2C), (0xDC, 0x160, 0x276C),
                (0x164, 0x1CC, 0x3200), (0x1CC, 0x234, 0x3D18)):
            with self.subTest(ret=hex(ret)):
                self.assertNotIn(ret, offsets)
                self.assertFalse((ROOT / "src/overlays" / placed(scene) /
                                  ("func_%08X.c" % (0x8018EFE8 + ret))).exists())
                self.assertEqual(data[ret:ret + 8], bytes.fromhex("0800e00321100000"))
                targets = [int.from_bytes(data[i:i + 4], "little")
                           for i in range(table, end, 4)]
                self.assertTrue(any(0x8018EFE8 + ret - 16 <= t <= 0x8018EFE8 + ret
                                    for t in targets))


class SceneE20MappingTests(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load(
            (ROOT / "configs/USA/overlays/scene_e20_cruiser.yaml").read_text())
        self.segment = self.config["segments"][0]

    def test_three_complete_functions_and_noncode_header(self):
        self.assertEqual(self.segment["vram"], 0x8018EFE8)
        self.assertEqual(self.config["sha1"],
                         "cb847aba4aa80d900b766aa03ca9e306edc140e8")
        self.assertEqual(normalized_rows(self.segment), [
            [0, "rodatabin", "scene_e20_header"],
            [0x24, ".rodata", "SceneE20_HoverOrbController"],
            [0x40, "c", "SceneE20_FlareParticle"],
            [0x768, "c", "SceneE20_HoverOrbController"],
            [0x1704, "c", "SceneE20_CommandEffectSlot"],
            [0x17F8, "data", "scene_e20_tail"],
        ])
        source = ROOT / "src/overlays/scene_e20_cruiser/SceneE20_CommandEffectSlot.c"
        self.assertEqual(source_quality.classify(source), "semantic_c")

    def test_retail_switch_targets_are_internal_not_function_entries(self):
        path = ROOT / self.config["options"]["target_path"]
        if not path.is_file():
            self.skipTest("local retail overlay required")
        data = path.read_bytes()
        self.assertEqual(hashlib.sha1(data).hexdigest(), self.config["sha1"])
        word = lambda offset: int.from_bytes(data[offset:offset + 4], "little")
        targets = [word(i) for i in range(0x24, 0x40, 4)]
        self.assertEqual(targets, [0x8018F95C, 0x8018FA04, 0x8018FAF4,
                                   0x8018FBC8, 0x8018FCC4, 0x8018FF38,
                                   0x8019008C])
        for target in targets:
            self.assertTrue(0x8018F750 < target < 0x801906EC)
        self.assertEqual(word(0x964), 0x8C22F00C)  # switch table at 8018F00C
        for start, end in ((0x40, 0x768), (0x768, 0x1704), (0x1704, 0x17F8)):
            self.assertEqual(word(start) >> 16, 0x27BD)
            self.assertEqual(word(end - 8), 0x03E00008)
            self.assertEqual(word(end - 4), 0)
        # Absolute jumps land on the frame restores, not eight bytes later.
        self.assertEqual(word(0xBC), 0x08063DC8)
        self.assertEqual(word(0x738), 0x8FBF0080)


class SceneE08MappingTests(SceneFunctionRangeMixin, unittest.TestCase):
    stack_epilogues = (0x6D14, 0x7A98, 0x863C, 0x922C, 0x9660)
    leaf_epilogues = (0x6694, 0x70D0, 0x73D4, 0x7E68, 0x8980)

    def setUp(self):
        self.config = yaml.safe_load(
            (ROOT / "configs/USA/overlays/scene_e08_chrysler.yaml").read_text())
        segment = self.config["segments"][0]
        self.assertEqual(segment["vram"], 0x8018EFE8)
        self.rows = [[r["start"], r["type"], r.get("name")]
                     if isinstance(r, dict) else r for r in segment["subsegments"]]

    def test_header_and_compiler_jump_tables_are_data(self):
        for name in ("SceneE08_UpdateFadeSlots", "SceneE08_InitParticleSlots"):
            source = find_definition(name, "src/overlays/scene_e08_chrysler")
            self.assertIn("void " + name + "(", source.read_text())
        self.assertEqual(self.rows[0], [0, "rodatabin", "scene_e08_header"])
        for table, size, parser in ((0x80, 0x80, 0x6418), (0x100, 0x84, 0x7164),
                                    (0x184, 4, 0x7164), (0x188, 0x68, 0x7C28),
                                    (0x1F0, 0x68, 0x8740)):
            self.assertTableOwnedBy(self.rows, table, size, parser)
        self.assertFalse((ROOT / "src/overlays/scene_e08_chrysler/scene_e08_header.c").exists())

    def test_ten_complete_c_functions_and_no_epilogue_stubs(self):
        ranges = {r[0]: (r, n[0]) for r, n in zip(self.rows, self.rows[1:])}
        for offset in self.stack_epilogues + self.leaf_epilogues:
            self.assertNotIn(offset, ranges)
        for offset, size, name in (
            (0x6418, 644, "RoomLib_HandlerDArgs"),
            (0x66A4, 136, "RoomLib_StateDispatchVariant2_8019568C"),
            (0x67D4, 1352, "RoomLib_HandlerD"),
            (0x703C, 156, "RoomLib_ResetSignalWithTargetGate"),
            (0x7164, 632, "RoomLib_HandlerEArgs"),
            (0x73E4, 136, "RoomLib_StateDispatchVariant2_801963CC"),
            (0x7514, 1420, "RoomLib_HandlerE"),
            (0x7C28, 584, "RoomLib_HandlerBArgs"),
            (0x8740, 584, "RoomLib_HandlerCArgs"),
            (0x8A28, 1148, "RoomLib_HandlerC"),
        ):
            with self.subTest(name=name):
                self.assertCompleteCFunction("scene_e08", self.rows, offset, size)

    def test_retail_return_paths_and_jump_table_ownership(self):
        path = ROOT / "original/USA/overlays/scene_e08.bin"
        if not path.is_file():
            self.skipTest("local retail overlay required")
        data = path.read_bytes()
        self.assertEqual(hashlib.sha1(data).hexdigest(),
                         "0561952b402bdd3f599bf37627a7d67737e8de9d")
        for offset in self.stack_epilogues:
            restore = int.from_bytes(data[offset - 4:offset], "little")
            self.assertEqual(restore >> 16, 0x27BD)
            self.assertTrue(0 < restore & 0xFFFF < 0x8000)
            self.assertEqual(data[offset:offset + 8], bytes.fromhex("0800e00300000000"))
        for offset in self.leaf_epilogues:
            self.assertEqual(data[offset:offset + 8], bytes.fromhex("0800e00321100000"))
        for table, end, owner, ret in (
            (0x80, 0x100, 0x6418, 0x6694),
            (0x100, 0x184, 0x7164, 0x73D4),
            (0x188, 0x1F0, 0x7C28, 0x7E68),
            (0x1F0, 0x258, 0x8740, 0x8980),
        ):
            targets = [int.from_bytes(data[i:i + 4], "little")
                       for i in range(table, end, 4)]
            self.assertIn(0x8018EFE8 + ret, targets)
            self.assertTrue(all(0x8018EFE8 + owner <= t <= 0x8018EFE8 + ret
                                for t in targets))
        # The reset's final conditional branch also targets its own leaf return.
        self.assertEqual(int.from_bytes(data[0x70C4:0x70C8], "little"), 0x10400002)


if __name__ == "__main__":
    unittest.main()
