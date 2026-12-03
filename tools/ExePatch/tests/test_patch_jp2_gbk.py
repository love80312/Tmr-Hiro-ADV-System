from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import patch_jp2_gbk as patcher


def make_test_exe() -> bytes:
    """Build a synthetic JP2-shaped PE image for byte-patch unit tests."""
    data = bytearray(patcher.EXPECTED_SIZE)
    data[0:2] = b"MZ"
    data[0x3C:0x40] = patcher.PE_OFFSET.to_bytes(4, "little")
    data[patcher.PE_OFFSET:patcher.PE_OFFSET + 4] = b"PE\0\0"

    coff = patcher.PE_OFFSET + 4
    data[coff:coff + 2] = patcher.EXPECTED_MACHINE.to_bytes(2, "little")
    data[coff + 2:coff + 4] = patcher.EXPECTED_SECTION_COUNT.to_bytes(2, "little")
    data[coff + 4:coff + 8] = patcher.EXPECTED_TIMESTAMP.to_bytes(4, "little")
    data[coff + 16:coff + 18] = (0xE0).to_bytes(2, "little")

    optional = coff + 20
    data[optional:optional + 2] = patcher.EXPECTED_OPTIONAL_MAGIC.to_bytes(2, "little")
    data[optional + 16:optional + 20] = patcher.EXPECTED_ENTRY_POINT.to_bytes(4, "little")
    data[optional + 28:optional + 32] = patcher.EXPECTED_IMAGE_BASE.to_bytes(4, "little")

    data[patcher.RESOLVER_CALL_OFFSET:patcher.RESOLVER_CALL_OFFSET + 5] = patcher.EXPECTED_RESOLVER_CALL
    for offset, old, _new, _description in patcher.PATCHES:
        data[offset:offset + len(old)] = old
    for offset, old, _new, _description in patcher.DYNAMIC_PROMPT_PATCHES:
        data[offset:offset + len(old)] = old
    return bytes(data)


def make_dialog_template() -> bytes:
    """Create a small standard Win32 DIALOG template with one button."""
    data = bytearray()
    data.extend(struct.pack("<IIHhhhh", 0x40, 0, 1, 0, 0, 140, 60))
    data.extend(b"\0\0")  # no menu
    data.extend(b"\0\0")  # default window class
    data.extend("ウィンドウ解像度設定\0".encode("utf-16le"))
    data.extend(struct.pack("<H", 9))
    data.extend("ＭＳ Ｐゴシック\0".encode("utf-16le"))
    while len(data) % 4:
        data.append(0)
    data.extend(struct.pack("<IIhhhhH", 0x50010000, 0, 7, 40, 126, 14, 1061))
    data.extend(struct.pack("<HH", 0xFFFF, 0x80))  # BUTTON class ordinal
    data.extend("次へ\0".encode("utf-16le"))
    data.extend(b"\0\0")  # no creation data
    return bytes(data)


def extract_title_and_first_control(template: bytes) -> tuple[str, str, tuple[int, int, int, int]]:
    style = patcher._u32(template, 0)
    pos = 18
    _kind, _value, pos = patcher._read_var(template, pos)  # menu
    _kind, _value, pos = patcher._read_var(template, pos)  # class
    _kind, title, pos = patcher._read_var(template, pos)
    if style & 0x40:
        pos += 2
        _kind, _font, pos = patcher._read_var(template, pos)
    pos = (pos + 3) & ~3
    coords = (
        patcher._i16(template, pos + 8),
        patcher._i16(template, pos + 10),
        patcher._i16(template, pos + 12),
        patcher._i16(template, pos + 14),
    )
    pos += 18
    _kind, _class, pos = patcher._read_var(template, pos)
    _kind, caption, pos = patcher._read_var(template, pos)
    return str(title), str(caption), coords


def make_resource_test_pe() -> bytes:
    """Build a minimal PE32 with all target dialog IDs in a .rsrc section."""
    file_size = 0x3000
    data = bytearray(file_size)
    data[0:2] = b"MZ"
    data[0x3C:0x40] = patcher.PE_OFFSET.to_bytes(4, "little")
    pe = patcher.PE_OFFSET
    data[pe:pe + 4] = b"PE\0\0"
    coff = pe + 4
    data[coff:coff + 2] = (0x14C).to_bytes(2, "little")
    data[coff + 2:coff + 4] = (4).to_bytes(2, "little")
    data[coff + 16:coff + 18] = (0xE0).to_bytes(2, "little")
    optional = coff + 20
    data[optional:optional + 2] = (0x10B).to_bytes(2, "little")
    data[optional + 8:optional + 12] = (0x1000).to_bytes(4, "little")
    data[optional + 32:optional + 36] = (0x1000).to_bytes(4, "little")
    data[optional + 36:optional + 40] = (0x200).to_bytes(4, "little")
    data[optional + 56:optional + 60] = (0x5000).to_bytes(4, "little")
    data[optional + 92:optional + 96] = (16).to_bytes(4, "little")
    data_dir = optional + 96
    struct.pack_into("<II", data, data_dir + 16, 0x4000, 0x800)
    section_table = optional + 0xE0
    sections = [
        (b".text", 0x200, 0x1000, 0x200, 0x200),
        (b".rdata", 0x200, 0x2000, 0x200, 0x400),
        (b".data", 0x200, 0x3000, 0x200, 0x600),
        (b".rsrc", 0x800, 0x4000, 0x1000, 0x2000),
    ]
    for index, (name, vsize, va, raw_size, raw_ptr) in enumerate(sections):
        p = section_table + index * 40
        data[p:p + len(name)] = name
        struct.pack_into("<IIII", data, p + 8, vsize, va, raw_size, raw_ptr)

    # Resource directory layout: root(type 5) -> 15 IDs -> language 1041 -> data entries.
    root = 0x2000
    type_dir = 24
    ids = list(patcher.DIALOG_IDS_TO_TRANSLATE)
    lang_dirs = type_dir + 16 + len(ids) * 8
    data_entries = lang_dirs + len(ids) * 24
    payloads = data_entries + len(ids) * 16
    payloads = (payloads + 3) & ~3

    struct.pack_into("<HH", data, root + 12, 0, 1)
    struct.pack_into("<II", data, root + 16, 5, 0x80000000 | type_dir)
    struct.pack_into("<HH", data, root + type_dir + 12, 0, len(ids))

    template = make_dialog_template()
    cursor = payloads
    for index, resource_id in enumerate(ids):
        id_entry = type_dir + 16 + index * 8
        lang_dir = lang_dirs + index * 24
        data_entry = data_entries + index * 16
        struct.pack_into("<II", data, root + id_entry, resource_id, 0x80000000 | lang_dir)
        struct.pack_into("<HH", data, root + lang_dir + 12, 0, 1)
        struct.pack_into("<II", data, root + lang_dir + 16, 1041, data_entry)
        struct.pack_into("<IIII", data, root + data_entry, 0x4000 + cursor, len(template), 0, 0)
        data[root + cursor:root + cursor + len(template)] = template
        cursor = (cursor + len(template) + 3) & ~3
    return bytes(data)


class PatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.original = make_test_exe()

    def test_modifies_only_declared_code_ranges_without_resource_mode(self) -> None:
        result = patcher.patch_bytes(self.original, require_exact_source=False, patch_dialogs=False)
        expected = bytearray(self.original)
        for offset, _old, new, _description in patcher.PATCHES:
            expected[offset:offset + len(new)] = new
        for offset, _old, new, _description in patcher.DYNAMIC_PROMPT_PATCHES:
            expected[offset:offset + len(new)] = new
        self.assertEqual(result, bytes(expected))

    def test_five_dynamic_text_markers_are_transcoded_to_gbk(self) -> None:
        expected = (
            (0xD18B0, bytes.fromhex("81 90 83 C3"), bytes.fromhex("A1 E7 A6 C5")),
            (0xD18B8, bytes.fromhex("81 90 83 C2"), bytes.fromhex("A1 E7 A6 C4")),
            (0xD18C0, bytes.fromhex("81 90 83 C1"), bytes.fromhex("A1 E7 A6 C3")),
            (0xD18C8, bytes.fromhex("81 90 83 C0"), bytes.fromhex("A1 E7 A6 C2")),
            (0xD18D0, bytes.fromhex("81 90 83 BF"), bytes.fromhex("A1 E7 A6 C1")),
        )
        actual = tuple((offset, old, new) for offset, old, new, _description in patcher.NAME_TOKEN_PATCHES)
        self.assertEqual(actual, expected)

    def test_startup_dynamic_prompts_are_transcoded_to_gbk(self) -> None:
        result = patcher.patch_bytes(self.original, require_exact_source=False, patch_dialogs=False)
        self.assertEqual(len(patcher.DYNAMIC_PROMPT_PATCHES), 27)
        for (offset, original_text, translated_text, _description), patch in zip(
            patcher.DYNAMIC_PROMPT_TEXTS, patcher.DYNAMIC_PROMPT_PATCHES
        ):
            patch_offset, original, padded, _desc = patch
            self.assertEqual(offset, patch_offset)
            self.assertEqual(original, original_text.encode("cp932"))
            encoded = translated_text.encode("gbk")
            self.assertLessEqual(len(encoded), len(original))
            self.assertEqual(padded, encoded + b"\0" * (len(original) - len(encoded)))
            self.assertEqual(result[offset:offset + len(original)], padded)
            self.assertEqual(result[offset:offset + len(encoded)].decode("gbk"), translated_text)
            self.assertEqual(result[offset + len(original)], self.original[offset + len(original)])

    def test_dynamic_prompt_patch_rejects_unexpected_original_bytes(self) -> None:
        data = bytearray(self.original)
        offset, _old, _new, _description = patcher.DYNAMIC_PROMPT_PATCHES[0]
        data[offset] ^= 0x01
        with self.assertRaisesRegex(patcher.PatchError, "動態提示字串位置"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_dynamic_prompt_patch_rejects_already_transcoded_text(self) -> None:
        once = patcher.patch_bytes(self.original, require_exact_source=False, patch_dialogs=False)
        # Restore the fixed byte patches to isolate the dynamic prompt re-entry check.
        data = bytearray(once)
        for offset, old, _new, _description in patcher.PATCHES:
            data[offset:offset + len(old)] = old
        with self.assertRaisesRegex(patcher.PatchError, "顯示設定流程文字看起來已經轉成 GBK"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_dynamic_prompt_patch_ranges_do_not_overlap(self) -> None:
        ranges = sorted(
            (offset, offset + len(original), description)
            for offset, original, _new, description in patcher.DYNAMIC_PROMPT_PATCHES
        )
        for previous, current in zip(ranges, ranges[1:]):
            self.assertLessEqual(previous[1], current[0], f"{previous[2]} overlaps {current[2]}")

    def test_dynamic_prompt_texts_fit_original_cp932_storage(self) -> None:
        for offset, original_text, translated_text, _description in patcher.DYNAMIC_PROMPT_TEXTS:
            original = original_text.encode("cp932")
            translated = translated_text.encode("gbk")
            self.assertLessEqual(len(translated), len(original), hex(offset))
            self.assertEqual(translated.decode("gbk"), translated_text)

    def test_keeps_original_resolver_call(self) -> None:
        result = patcher.patch_bytes(self.original, require_exact_source=False, patch_dialogs=False)
        start = patcher.RESOLVER_CALL_OFFSET
        self.assertEqual(result[start:start + 5], patcher.EXPECTED_RESOLVER_CALL)

    def test_rewrites_dialog_strings_as_utf16le(self) -> None:
        original = make_dialog_template()
        rewritten, changed = patcher.rewrite_dialog_template(original)
        title, caption, coords = extract_title_and_first_control(rewritten)
        self.assertEqual(title, "視窗解析度設定")
        self.assertEqual(caption, "下一步")
        self.assertEqual(coords, (7, 40, 126, 14))
        self.assertEqual(changed, 2)
        self.assertIn("視窗解析度設定".encode("utf-16le"), rewritten)
        self.assertIn("下一步".encode("utf-16le"), rewritten)
        self.assertNotIn("ウィンドウ解像度設定".encode("utf-16le"), rewritten)

    def test_dialog_rewrite_keeps_font_and_control_identifiers(self) -> None:
        original = make_dialog_template()
        rewritten, _ = patcher.rewrite_dialog_template(original)
        self.assertIn("ＭＳ Ｐゴシック".encode("utf-16le"), rewritten)
        self.assertIn(struct.pack("<H", 1061), rewritten)
        self.assertIn(struct.pack("<H", 0x80), rewritten)

    def test_dialog_translation_scope_contains_startup_and_display_settings(self) -> None:
        self.assertEqual(len(patcher.DIALOG_IDS_TO_TRANSLATE), 15)
        self.assertIn(120, patcher.DIALOG_IDS_TO_TRANSLATE)
        self.assertIn(126, patcher.DIALOG_IDS_TO_TRANSLATE)
        self.assertIn(135, patcher.DIALOG_IDS_TO_TRANSLATE)

    def test_resource_directory_repoints_all_translated_dialogs(self) -> None:
        original = make_resource_test_pe()
        rewritten, changed, dialog_count = patcher._patch_dialog_resources(original)
        self.assertEqual(dialog_count, 15)
        self.assertGreaterEqual(changed, 30)
        self.assertGreater(len(rewritten), len(original))

        # The root resource data directory remains at the same RVA.
        optional = patcher.PE_OFFSET + 24
        resource_directory = optional + 96 + 16
        self.assertEqual(patcher._u32(rewritten, resource_directory), 0x4000)
        self.assertGreater(patcher._u32(rewritten, resource_directory + 4), 0x800)

        # Every target data entry now points into the appended part of .rsrc.
        _optional, dd, _table, _align, sections = patcher._read_section_table(rewritten)
        root = patcher._rva_to_offset(patcher._u32(rewritten, dd + 16), sections)
        found = {}
        for path, entry in patcher._walk_resource_leaves(rewritten, root):
            if len(path) == 3 and path[0] == 5 and path[2] == 1041:
                found[path[1]] = entry
        for resource_id in patcher.DIALOG_IDS_TO_TRANSLATE:
            entry = found[resource_id]
            rva = patcher._u32(rewritten, entry)
            size = patcher._u32(rewritten, entry + 4)
            self.assertGreaterEqual(rva, 0x5000)
            offset = patcher._rva_to_offset(rva, sections)
            self.assertEqual(patcher.rewrite_dialog_template(rewritten[offset:offset + size])[1], 0)
        self.assertEqual(rewritten[0x1000:0x1800], original[0x1000:0x1800])

    def test_rejects_wrong_file_size(self) -> None:
        with self.assertRaisesRegex(patcher.PatchError, "檔案大小不符"):
            patcher.patch_bytes(self.original[:-1], require_exact_source=False, patch_dialogs=False)

    def test_rejects_wrong_pe_signature(self) -> None:
        data = bytearray(self.original)
        data[patcher.PE_OFFSET:patcher.PE_OFFSET + 4] = b"NOPE"
        with self.assertRaisesRegex(patcher.PatchError, "PE"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_rejects_wrong_machine(self) -> None:
        data = bytearray(self.original)
        coff = patcher.PE_OFFSET + 4
        data[coff:coff + 2] = (0x8664).to_bytes(2, "little")
        with self.assertRaisesRegex(patcher.PatchError, "CPU 架構"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_rejects_wrong_timestamp(self) -> None:
        data = bytearray(self.original)
        coff = patcher.PE_OFFSET + 4
        data[coff + 4:coff + 8] = (0x12345678).to_bytes(4, "little")
        with self.assertRaisesRegex(patcher.PatchError, "PE 時間戳記"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_rejects_known_broken_fixed_cp936_build(self) -> None:
        data = bytearray(self.original)
        start = patcher.RESOLVER_CALL_OFFSET
        data[start:start + 5] = patcher.BROKEN_HARDCODED_CP936
        with self.assertRaisesRegex(patcher.PatchError, "固定 CP936"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_rejects_unknown_resolver_bytes(self) -> None:
        data = bytearray(self.original)
        data[patcher.RESOLVER_CALL_OFFSET] = 0x90
        with self.assertRaisesRegex(patcher.PatchError, "字碼頁解析函式呼叫不符"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_rejects_changed_patch_site(self) -> None:
        data = bytearray(self.original)
        data[patcher.PATCHES[1][0]] = 0x00
        with self.assertRaisesRegex(patcher.PatchError, "修改位置"):
            patcher.patch_bytes(bytes(data), require_exact_source=False, patch_dialogs=False)

    def test_rejects_already_patched_image(self) -> None:
        once = patcher.patch_bytes(self.original, require_exact_source=False, patch_dialogs=False)
        with self.assertRaisesRegex(patcher.PatchError, "已經套用過"):
            patcher.patch_bytes(once, require_exact_source=False, patch_dialogs=False)

    def test_strict_mode_rejects_non_repository_fixture(self) -> None:
        with self.assertRaisesRegex(patcher.PatchError, "Git blob SHA-1 不符"):
            patcher.patch_bytes(self.original, require_exact_source=True, patch_dialogs=False)

    def test_patch_file_does_not_overwrite_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            source = folder / "JP2.exe"
            output = folder / "JP2_GBK.exe"
            source.write_bytes(self.original)
            output.write_bytes(b"KEEP")
            with self.assertRaisesRegex(patcher.PatchError, "輸出檔已存在"):
                patcher.patch_file(source, output)
            self.assertEqual(output.read_bytes(), b"KEEP")

    def test_patch_file_rejects_same_input_and_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "JP2.exe"
            source.write_bytes(self.original)
            with self.assertRaisesRegex(patcher.PatchError, "不能與來源 EXE 相同"):
                patcher.patch_file(source, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
