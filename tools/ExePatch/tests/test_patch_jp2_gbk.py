from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import patch_jp2_gbk as patcher


def make_test_exe() -> bytes:
    """Build a synthetic JP2-shaped PE image for patch-engine unit tests."""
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
    return bytes(data)


class PatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.original = make_test_exe()

    def test_modifies_only_declared_ranges(self) -> None:
        result = patcher.patch_bytes(self.original, require_exact_source=False)
        expected = bytearray(self.original)
        for offset, _old, new, _description in patcher.PATCHES:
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
        actual = tuple(
            (offset, old, new)
            for offset, old, new, _description in patcher.NAME_TOKEN_PATCHES
        )
        self.assertEqual(actual, expected)

    def test_keeps_original_resolver_call(self) -> None:
        result = patcher.patch_bytes(self.original, require_exact_source=False)
        start = patcher.RESOLVER_CALL_OFFSET
        self.assertEqual(result[start:start + 5], patcher.EXPECTED_RESOLVER_CALL)

    def test_rejects_wrong_file_size(self) -> None:
        with self.assertRaisesRegex(patcher.PatchError, "檔案大小不符"):
            patcher.patch_bytes(self.original[:-1], require_exact_source=False)

    def test_rejects_wrong_pe_signature(self) -> None:
        data = bytearray(self.original)
        data[patcher.PE_OFFSET:patcher.PE_OFFSET + 4] = b"NOPE"
        with self.assertRaisesRegex(patcher.PatchError, "PE"):
            patcher.patch_bytes(bytes(data), require_exact_source=False)

    def test_rejects_wrong_machine(self) -> None:
        data = bytearray(self.original)
        coff = patcher.PE_OFFSET + 4
        data[coff:coff + 2] = (0x8664).to_bytes(2, "little")
        with self.assertRaisesRegex(patcher.PatchError, "CPU 架構"):
            patcher.patch_bytes(bytes(data), require_exact_source=False)

    def test_rejects_wrong_timestamp(self) -> None:
        data = bytearray(self.original)
        coff = patcher.PE_OFFSET + 4
        data[coff + 4:coff + 8] = (0x12345678).to_bytes(4, "little")
        with self.assertRaisesRegex(patcher.PatchError, "PE 時間戳記"):
            patcher.patch_bytes(bytes(data), require_exact_source=False)

    def test_rejects_known_broken_fixed_cp936_build(self) -> None:
        data = bytearray(self.original)
        start = patcher.RESOLVER_CALL_OFFSET
        data[start:start + 5] = patcher.BROKEN_HARDCODED_CP936
        with self.assertRaisesRegex(patcher.PatchError, "固定 CP936"):
            patcher.patch_bytes(bytes(data), require_exact_source=False)

    def test_rejects_unknown_resolver_bytes(self) -> None:
        data = bytearray(self.original)
        data[patcher.RESOLVER_CALL_OFFSET] = 0x90
        with self.assertRaisesRegex(patcher.PatchError, "字碼頁解析函式呼叫不符"):
            patcher.patch_bytes(bytes(data), require_exact_source=False)

    def test_rejects_changed_patch_site(self) -> None:
        data = bytearray(self.original)
        data[patcher.PATCHES[1][0]] = 0x00
        with self.assertRaisesRegex(patcher.PatchError, "修改位置"):
            patcher.patch_bytes(bytes(data), require_exact_source=False)

    def test_rejects_already_patched_image(self) -> None:
        once = patcher.patch_bytes(self.original, require_exact_source=False)
        with self.assertRaisesRegex(patcher.PatchError, "已經套用過"):
            patcher.patch_bytes(once, require_exact_source=False)

    def test_strict_mode_rejects_non_repository_fixture(self) -> None:
        with self.assertRaisesRegex(patcher.PatchError, "Git blob SHA-1 不符"):
            patcher.patch_bytes(self.original, require_exact_source=True)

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
