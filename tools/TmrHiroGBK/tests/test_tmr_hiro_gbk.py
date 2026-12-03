from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tmr_hiro_gbk_patcher import (
    PatcherError,
    analyze_bytes,
    patch_file,
    PUNCTUATION_MAP,
    FONT_ARG_PREFIX,
    FONT_ARG_SUFFIX,
    TWB_TABLE_MARKER,
    TWB_TABLE_SENTINEL,
)


def _put_u16(buf: bytearray, offset: int, value: int) -> None:
    struct.pack_into("<H", buf, offset, value)


def _put_u32(buf: bytearray, offset: int, value: int) -> None:
    struct.pack_into("<I", buf, offset, value)


def build_sample_pe(charset: int = 0x80, resolver_ok: bool = True) -> bytes:
    """Build a small synthetic PE with the observed Tmr-Hiro engine signatures."""
    data = bytearray(0x3400)
    data[:2] = b"MZ"
    _put_u32(data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\x00\x00"
    coff = 0x84
    _put_u16(data, coff, 0x14C)
    _put_u16(data, coff + 2, 3)
    _put_u16(data, coff + 16, 0xE0)
    opt = coff + 20
    _put_u16(data, opt, 0x10B)
    _put_u32(data, opt + 16, 0x1000)
    _put_u32(data, opt + 28, 0x400000)
    _put_u32(data, opt + 92, 16)
    _put_u32(data, opt + 96 + 8, 0x2000)
    _put_u32(data, opt + 96 + 12, 0x100)
    _put_u32(data, opt + 60, 0x400)

    sh = opt + 0xE0
    sections = [
        (b".text", 0x1000, 0x1000, 0x400, 0x1000, 0x60000020),
        (b".rdata", 0x2000, 0x1000, 0x1400, 0x1000, 0x40000040),
        (b".data", 0x3000, 0x1000, 0x2400, 0x1000, 0xC0000040),
    ]
    for i, (name, va, vs, raw, rs, flags) in enumerate(sections):
        o = sh + i * 40
        data[o:o + len(name)] = name
        _put_u32(data, o + 8, vs)
        _put_u32(data, o + 12, va)
        _put_u32(data, o + 16, rs)
        _put_u32(data, o + 20, raw)
        _put_u32(data, o + 36, flags)

    def rva_to_raw(rva: int) -> int:
        if 0x1000 <= rva < 0x2000:
            return 0x400 + rva - 0x1000
        if 0x2000 <= rva < 0x3000:
            return 0x1400 + rva - 0x2000
        if 0x3000 <= rva < 0x4000:
            return 0x2400 + rva - 0x3000
        raise AssertionError(hex(rva))

    # Import descriptors: KERNEL32.DLL + GDI32.DLL.
    descs = [
        (0x2100, 0x2040, 0x2200),
        (0x2140, 0x2050, 0x2240),
    ]
    for idx, (oft, name_rva, ft) in enumerate(descs):
        o = rva_to_raw(0x2000) + idx * 20
        _put_u32(data, o, oft)
        _put_u32(data, o + 12, name_rva)
        _put_u32(data, o + 16, ft)
    data[rva_to_raw(0x2040):rva_to_raw(0x2040) + 13] = b"KERNEL32.DLL\x00"
    data[rva_to_raw(0x2050):rva_to_raw(0x2050) + 9] = b"GDI32.DLL\x00"

    kernel_apis = ["GetACP", "GetOEMCP", "MultiByteToWideChar", "WideCharToMultiByte", "GetCPInfo"]
    for i, name in enumerate(kernel_apis):
        name_rva = 0x2300 + i * 0x20
        thunk = rva_to_raw(0x2100) + i * 4
        iat = rva_to_raw(0x2200) + i * 4
        _put_u32(data, thunk, name_rva)
        _put_u32(data, iat, 0x77000000 + i)
        data[rva_to_raw(name_rva):rva_to_raw(name_rva) + 2] = b"\x00\x00"
        data[rva_to_raw(name_rva) + 2:rva_to_raw(name_rva) + 2 + len(name) + 1] = name.encode("ascii") + b"\x00"
    create_font_name_rva = 0x2420
    _put_u32(data, rva_to_raw(0x2140), create_font_name_rva)
    _put_u32(data, rva_to_raw(0x2240), 0x77123456)
    data[rva_to_raw(create_font_name_rva):rva_to_raw(create_font_name_rva) + 2] = b"\x00\x00"
    data[rva_to_raw(create_font_name_rva) + 2:rva_to_raw(create_font_name_rva) + 13] = b"CreateFontA\x00"

    # Code-page resolver caller at RVA 0x1100; helper begins at 0x1180.
    code = rva_to_raw(0x1100)
    displacement = 0x1180 - (0x1100 + 5)
    data[code:code + 10] = b"\xE8" + struct.pack("<i", displacement) + bytes.fromhex("8B D8 59 3B 1D")
    if not resolver_ok:
        data[code] = 0xB8
    helper = rva_to_raw(0x1180)
    helper_bytes = bytearray(bytes.fromhex("8B 44 24 04 83 25 00 31 00 00 00 83 F8 FE 75 10 C7 05 00 31 00 00 01 00 00 00 FF 25"))
    helper_bytes += struct.pack("<I", 0x400000 + 0x2200 + 4)  # GetOEMCP IAT VA
    helper_bytes += bytes.fromhex("83 F8 FD 75 10 C7 05 00 31 00 00 01 00 00 00 FF 25")
    helper_bytes += struct.pack("<I", 0x400000 + 0x2200)  # GetACP IAT VA
    helper_bytes += bytes.fromhex("83 F8 FC 75 0F A1 00 31 00 00 C7 05 00 31 00 00 01 00 00 00 C3 8B 44 24 04 2D A4 03 00 00 74 22 83 E8 04 74 17 83 E8 0D 74 0C 48 74 03 33 C0 C3 B8 04 04 00 00 C3")
    data[helper:helper + len(helper_bytes)] = helper_bytes

    # CreateFontA argument block. The lfCharSet argument is the single 0x80 byte.
    create_font_iat_va = 0x400000 + 0x2240
    font_block = FONT_ARG_PREFIX + bytes([charset]) + FONT_ARG_SUFFIX + struct.pack("<I", create_font_iat_va)
    font_start = rva_to_raw(0x1300)
    data[font_start:font_start + len(font_block)] = font_block

    # Aligned TWB_AUTO/TWB_CLOSE punctuation table in writable .data.
    marker_at = rva_to_raw(0x3100)
    data[marker_at:marker_at + len(TWB_TABLE_MARKER)] = TWB_TABLE_MARKER
    items = [bytes.fromhex("81 40"), b"\x66\x00", bytes.fromhex("81 9F"), bytes.fromhex("81 5B"),
             bytes.fromhex("81 60"), bytes.fromhex("82 E5"), bytes.fromhex("82 E3"), bytes.fromhex("82 E1"),
             bytes.fromhex("82 A7"), bytes.fromhex("82 A5"), bytes.fromhex("82 A3"), bytes.fromhex("82 A1"),
             bytes.fromhex("82 9F"), bytes.fromhex("82 C1"), bytes.fromhex("81 4A"), bytes.fromhex("81 48"),
             bytes.fromhex("81 49"), bytes.fromhex("81 42"), bytes.fromhex("81 41"), bytes.fromhex("81 69"),
             bytes.fromhex("81 77"), bytes.fromhex("81 75"), bytes.fromhex("81 78"), bytes.fromhex("81 76"),
             bytes.fromhex("81 6A")]
    table = b"".join(x + b"\x00\x00" for x in items) + TWB_TABLE_SENTINEL
    table_at = marker_at + len(TWB_TABLE_MARKER)
    data[table_at:table_at + len(table)] = table
    return bytes(data)


class PatcherTests(unittest.TestCase):
    def test_identifies_synthetic_engine(self):
        report = analyze_bytes(build_sample_pe())
        self.assertTrue(report["engine"]["identified"])
        self.assertEqual(report["status"], "needs_patch")
        self.assertEqual(report["patch_count"], 6)
        self.assertTrue(report["codepage_resolver"]["found"])
        self.assertFalse(report["codepage_resolver"]["modified"])

    def test_punctuation_table_maps_five_known_pairs(self):
        report = analyze_bytes(build_sample_pe())
        descriptions = "\n".join(p["description"] for p in report["patches"])
        for old, new in PUNCTUATION_MAP.items():
            self.assertIn(old.hex(" ").upper(), descriptions)
            self.assertIn(new.hex(" ").upper(), descriptions)

    def test_already_patched_image_is_idempotently_detected(self):
        original = build_sample_pe()
        report = analyze_bytes(original)
        patched = bytearray(original)
        for item in report["patches"]:
            off = int(item["file_offset"], 16)
            old = bytes.fromhex(item["original_hex"])
            new = bytes.fromhex(item["replacement_hex"])
            patched[off:off + len(old)] = new
        after = analyze_bytes(bytes(patched))
        self.assertEqual(after["status"], "already_gbk")
        self.assertEqual(after["patch_count"], 0)

    def test_rejects_broken_codepage_resolver(self):
        with self.assertRaises(PatcherError):
            analyze_bytes(build_sample_pe(resolver_ok=False))

    def test_rejects_wrong_charset_value(self):
        with self.assertRaises(PatcherError):
            analyze_bytes(build_sample_pe(charset=0x81))

    def test_rejects_non_pe(self):
        with self.assertRaises(PatcherError):
            analyze_bytes(b"not an exe")

    def test_patch_file_preserves_input_and_length(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sample.exe"
            output = root / "sample_GBK.exe"
            original = build_sample_pe()
            source.write_bytes(original)
            result_path, report = patch_file(source, output)
            # Windows may resolve the same temporary folder through an 8.3 short path.
            # Compare file identity instead of the textual spelling of the paths.
            self.assertTrue(result_path.samefile(output))
            self.assertEqual(source.read_bytes(), original)
            patched = output.read_bytes()
            self.assertEqual(len(patched), len(original))
            self.assertTrue(report["resolver_unchanged"])
            self.assertTrue(report["length_unchanged"])
            self.assertEqual(analyze_bytes(patched)["status"], "already_gbk")

    def test_refuses_to_overwrite_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sample.exe"
            output = root / "sample_GBK.exe"
            source.write_bytes(build_sample_pe())
            output.write_bytes(b"keep")
            with self.assertRaises(PatcherError):
                patch_file(source, output)
            self.assertEqual(output.read_bytes(), b"keep")

    def test_refuses_to_overwrite_source(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "sample.exe"
            source.write_bytes(build_sample_pe())
            with self.assertRaises(PatcherError):
                patch_file(source, source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
