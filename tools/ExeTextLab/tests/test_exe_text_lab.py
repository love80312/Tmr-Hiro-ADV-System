from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import exe_text_lab as lab


def make_pe32(payload: bytes = b"", *, resource_rva: int = 0, resource_size: int = 0) -> bytes:
    data = bytearray(0x800)
    data[:2] = b"MZ"
    data[0x3C:0x40] = (0x80).to_bytes(4, "little")
    p = 0x80
    data[p:p + 4] = b"PE\0\0"
    coff = p + 4
    data[coff:coff + 2] = (0x14C).to_bytes(2, "little")
    data[coff + 2:coff + 4] = (1).to_bytes(2, "little")
    data[coff + 4:coff + 8] = (0x12345678).to_bytes(4, "little")
    data[coff + 16:coff + 18] = (0xE0).to_bytes(2, "little")
    opt = coff + 20
    data[opt:opt + 2] = (0x10B).to_bytes(2, "little")
    data[opt + 16:opt + 20] = (0x1000).to_bytes(4, "little")
    data[opt + 28:opt + 32] = (0x400000).to_bytes(4, "little")
    data[opt + 68:opt + 70] = (3).to_bytes(2, "little")
    data[opt + 92:opt + 96] = (16).to_bytes(4, "little")
    data[opt + 96 + 16:opt + 96 + 20] = resource_rva.to_bytes(4, "little")
    data[opt + 96 + 20:opt + 96 + 24] = resource_size.to_bytes(4, "little")
    sec = opt + 0xE0
    data[sec:sec + 8] = b".rdata\0\0"
    data[sec + 8:sec + 12] = (0x600).to_bytes(4, "little")
    data[sec + 12:sec + 16] = (0x1000).to_bytes(4, "little")
    data[sec + 16:sec + 20] = (0x600).to_bytes(4, "little")
    data[sec + 20:sec + 24] = (0x200).to_bytes(4, "little")
    data[sec + 36:sec + 40] = (0x40000040).to_bytes(4, "little")
    if payload:
        data[0x200:0x200 + len(payload)] = payload
    return bytes(data)


def make_pe64() -> bytes:
    data = bytearray(0x800)
    data[:2] = b"MZ"
    data[0x3C:0x40] = (0x80).to_bytes(4, "little")
    p = 0x80
    data[p:p + 4] = b"PE\0\0"
    coff = p + 4
    data[coff:coff + 2] = (0x8664).to_bytes(2, "little")
    data[coff + 2:coff + 4] = (1).to_bytes(2, "little")
    data[coff + 16:coff + 18] = (0xF0).to_bytes(2, "little")
    opt = coff + 20
    data[opt:opt + 2] = (0x20B).to_bytes(2, "little")
    data[opt + 16:opt + 20] = (0x1000).to_bytes(4, "little")
    data[opt + 24:opt + 32] = (0x140000000).to_bytes(8, "little")
    data[opt + 68:opt + 70] = (3).to_bytes(2, "little")
    data[opt + 108:opt + 112] = (16).to_bytes(4, "little")
    sec = opt + 0xF0
    data[sec:sec + 8] = b".rdata\0\0"
    data[sec + 8:sec + 12] = (0x600).to_bytes(4, "little")
    data[sec + 12:sec + 16] = (0x1000).to_bytes(4, "little")
    data[sec + 16:sec + 20] = (0x600).to_bytes(4, "little")
    data[sec + 20:sec + 24] = (0x200).to_bytes(4, "little")
    data[sec + 36:sec + 40] = (0x40000040).to_bytes(4, "little")
    return bytes(data)


def make_pe_with_optional_header(optional_magic: int, declared_size: int, available_size: int) -> bytes:
    """Build a small PE header for truncation and minimum-size regression tests."""
    data = bytearray(0x80 + 24 + available_size)
    data[:2] = b"MZ"
    data[0x3C:0x40] = (0x80).to_bytes(4, "little")
    pe_offset = 0x80
    data[pe_offset:pe_offset + 4] = b"PE\0\0"
    coff = pe_offset + 4
    data[coff:coff + 2] = (0x14C if optional_magic == 0x10B else 0x8664).to_bytes(2, "little")
    data[coff + 2:coff + 4] = (0).to_bytes(2, "little")
    data[coff + 16:coff + 18] = declared_size.to_bytes(2, "little")
    optional = coff + 20
    if available_size >= 2:
        data[optional:optional + 2] = optional_magic.to_bytes(2, "little")
    return bytes(data)


def var_string(text: str) -> bytes:
    return text.encode("utf-16le") + b"\0\0"


def make_standard_dialog() -> bytes:
    out = bytearray()
    out += (0x40).to_bytes(4, "little")  # DS_SETFONT
    out += (0).to_bytes(4, "little")
    out += (1).to_bytes(2, "little")
    out += b"\0" * 8  # x, y, cx, cy
    out += b"\0\0"  # menu
    out += b"\0\0"  # class
    out += var_string("Dialog標題")
    out += (9).to_bytes(2, "little")
    out += var_string("MS Shell Dlg")
    while len(out) % 4:
        out += b"\0"
    out += (0).to_bytes(4, "little")  # style
    out += (0).to_bytes(4, "little")  # exstyle
    out += b"\0" * 8
    out += (100).to_bytes(2, "little")
    out += (0xFFFF).to_bytes(2, "little") + (128).to_bytes(2, "little")
    out += var_string("確定")
    out += (0).to_bytes(2, "little")
    return bytes(out)


class PEParsingTests(unittest.TestCase):
    def test_reads_pe32_header_and_section(self):
        pe = lab.PEImage(make_pe32())
        self.assertEqual(pe.pe_kind, "PE32")
        self.assertEqual(pe.machine, 0x14C)
        self.assertEqual(pe.sections[0].name, ".rdata")
        self.assertEqual(pe.rva_to_offset(0x1000), 0x200)
        self.assertEqual(pe.rva_to_offset(0x1010), 0x210)

    def test_rejects_non_pe(self):
        with self.assertRaises(lab.ExeTextLabError):
            lab.PEImage(b"not an exe")

    def test_reads_pe32_plus_header(self):
        pe = lab.PEImage(make_pe64())
        self.assertEqual(pe.pe_kind, "PE32+")
        self.assertEqual(pe.machine, 0x8664)
        self.assertEqual(pe.image_base, 0x140000000)

    def test_rejects_truncated_pe32_optional_header_without_struct_error(self):
        data = make_pe_with_optional_header(0x10B, declared_size=0xE0, available_size=30)
        with self.assertRaisesRegex(lab.ExeTextLabError, "Optional Header 超出檔案範圍"):
            lab.PEImage(data)

    def test_rejects_truncated_pe32_plus_optional_header_without_struct_error(self):
        data = make_pe_with_optional_header(0x20B, declared_size=0xF0, available_size=30)
        with self.assertRaisesRegex(lab.ExeTextLabError, "Optional Header 超出檔案範圍"):
            lab.PEImage(data)

    def test_rejects_pe32_optional_header_shorter_than_required_fields(self):
        data = make_pe_with_optional_header(0x10B, declared_size=95, available_size=95)
        with self.assertRaisesRegex(lab.ExeTextLabError, "長度不足"):
            lab.PEImage(data)

    def test_rejects_pe32_plus_optional_header_shorter_than_required_fields(self):
        data = make_pe_with_optional_header(0x20B, declared_size=111, available_size=111)
        with self.assertRaisesRegex(lab.ExeTextLabError, "長度不足"):
            lab.PEImage(data)

    def test_rejects_bad_section_range(self):
        data = bytearray(make_pe32())
        sec = 0x80 + 4 + 20 + 0xE0
        data[sec + 20:sec + 24] = (0x7F0).to_bytes(4, "little")
        with self.assertRaises(lab.ExeTextLabError):
            lab.PEImage(bytes(data))

    def test_parses_standard_dialog_unicode_text(self):
        resource = {"type": "5", "name": "55", "language": "1041", "file_offset": 0x200, "size": 100}
        parsed = lab.parse_dialog_resource(make_standard_dialog(), resource)
        self.assertEqual(parsed["template"], "DLGTEMPLATE")
        self.assertEqual(parsed["title"], "Dialog標題")
        self.assertEqual(parsed["controls"][0]["text"], "確定")
        self.assertEqual(parsed["controls"][0]["id"], 100)

    def test_parses_string_table_block(self):
        blob = bytearray()
        values = ["第一項", "第二項"] + [""] * 14
        for text in values:
            raw = text.encode("utf-16le")
            blob += (len(text)).to_bytes(2, "little") + raw
        rows = lab.parse_string_table(bytes(blob), {"name": "3"})
        self.assertEqual(rows[0]["string_id"], 32)
        self.assertEqual(rows[0]["text"], "第一項")
        self.assertEqual(rows[1]["string_id"], 33)


class StringScanTests(unittest.TestCase):
    def test_scans_cp932_candidate(self):
        txt = "設定を保存します".encode("cp932") + b"\0"
        data = make_pe32(txt)
        pe = lab.PEImage(data)
        rows = lab.scan_ansi(data, ".rdata", 0x200, 0x200 + len(txt), ("cp932", "gbk"))
        self.assertTrue(any(r["encoding"] == "cp932" and "設定" in r["text"] for r in rows))

    def test_scans_gbk_candidate(self):
        txt = "繁體中文設定".encode("gbk") + b"\0"
        data = make_pe32(txt)
        rows = lab.scan_ansi(data, ".rdata", 0x200, 0x200 + len(txt), ("gbk",))
        self.assertTrue(any(r["encoding"] == "gbk" and "繁體中文" in r["text"] for r in rows))

    def test_scans_utf16le(self):
        txt = "正體中文設定".encode("utf-16le") + b"\0\0"
        data = make_pe32(txt)
        rows = lab.scan_utf16(data, ".rdata", 0x200, 0x200 + len(txt), "little")
        self.assertTrue(any(r["text"] == "正體中文設定" for r in rows))

    def test_finds_short_fullwidth_dollar_dynamic_marker(self):
        for encoding, payload in (("cp932", bytes.fromhex("81 90 83 C0")), ("gbk", bytes.fromhex("A1 E7 A6 C2"))):
            data = make_pe32(payload + b"\0")
            rows = lab.scan_ansi(data, ".rdata", 0x200, 0x205, (encoding,))
            self.assertTrue(any(row["encoding"] == encoding and row["text"] == "＄β" for row in rows))

    def test_ascii_is_not_duplicated_as_multibyte(self):
        raw = b"Hello World\0"
        rows = lab.scan_ansi(raw, ".rdata", 0, len(raw), ("cp932", "gbk", "big5"))
        self.assertEqual([r["encoding"] for r in rows], ["ascii"])


class PatchProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        payload = b"Old Japanese text\0" + "設定です".encode("cp932") + b"\0"
        self.source = self.root / "source.exe"
        self.source.write_bytes(make_pe32(payload))

    def tearDown(self):
        self.temp.cleanup()

    def test_build_and_apply_text_profile(self):
        data = self.source.read_bytes()
        offset = data.index(b"Old Japanese text")
        original = data[offset:offset + len(b"Old Japanese text\0")]
        profile = lab.build_patch_profile(self.source, [{
            "offset": offset, "original_hex": original.hex(),
            "replacement_text": "New English text", "encoding": "ascii",
            "terminator_hex": "00", "padding_hex": "00", "description": "test",
        }])
        output = self.root / "patched.exe"
        lab.apply_patch_profile(self.source, profile, output)
        changed = output.read_bytes()
        self.assertEqual(len(changed), len(data))
        self.assertIn(b"New English text\0", changed)
        self.assertEqual(self.source.read_bytes(), data)

    def test_rejects_wrong_original_bytes(self):
        profile = {"format": "exetextlab-patch-profile", "profile_version": 1,
                   "patches": [{"offset": "0x200", "original_hex": "00 00", "replacement_hex": "01 01"}]}
        with self.assertRaisesRegex(lab.ExeTextLabError, "原始位元組不符"):
            lab.apply_patch_profile(self.source, profile, self.root / "bad.exe")

    def test_converts_cp932_text_to_gbk_in_place(self):
        original = "設定".encode("cp932") + b"\0"
        source = self.root / "cp932.exe"
        source.write_bytes(make_pe32(original))
        source_data = source.read_bytes()
        offset = source_data.index(original)
        profile = lab.build_patch_profile(source, [{
            "offset": offset, "original_hex": original.hex(" "),
            "replacement_text": "配置", "encoding": "gbk",
            "terminator_hex": "00", "padding_hex": "00",
            "description": "CP932 to GBK test",
        }])
        output = self.root / "converted.exe"
        lab.apply_patch_profile(source, profile, output)
        changed = output.read_bytes()
        expected = "配置".encode("gbk") + b"\0"
        self.assertEqual(changed[offset:offset + len(expected)], expected)

    def test_rejects_sha256_mismatch(self):
        profile = {"format": "exetextlab-patch-profile", "profile_version": 1,
                   "target": {"sha256": "0" * 64},
                   "patches": [{"offset": "0x200", "original_hex": "4D 5A", "replacement_hex": "4D 5A"}]}
        with self.assertRaisesRegex(lab.ExeTextLabError, "SHA-256"):
            lab.apply_patch_profile(self.source, profile, self.root / "bad.exe")

    def test_rejects_overlapping_patches(self):
        data = self.source.read_bytes()
        first = data[0x200:0x204]
        second = data[0x202:0x205]
        with self.assertRaisesRegex(lab.ExeTextLabError, "重疊"):
            lab.build_patch_profile(self.source, [
                {"offset": 0x200, "original_hex": first.hex(), "replacement_hex": first.hex()},
                {"offset": 0x202, "original_hex": second.hex(), "replacement_hex": second.hex()},
            ])

    def test_rejects_replacement_that_does_not_fit(self):
        with self.assertRaisesRegex(lab.ExeTextLabError, "超過原字串空間"):
            lab.build_patch_profile(self.source, [{
                "offset": 0x200, "original_hex": "4D 5A 00",
                "replacement_text": "This is too long", "encoding": "ascii",
            }])

    def test_never_overwrites_existing_output(self):
        output = self.root / "keep.exe"
        output.write_bytes(b"KEEP")
        profile = {"format": "exetextlab-patch-profile", "profile_version": 1,
                   "patches": [{"offset": "0x200", "original_hex": "4D 5A", "replacement_hex": "4D 5A"}]}
        with self.assertRaisesRegex(lab.ExeTextLabError, "拒絕覆蓋"):
            lab.apply_patch_profile(self.source, profile, output)
        self.assertEqual(output.read_bytes(), b"KEEP")

    def test_rejects_same_source_and_output(self):
        profile = {"format": "exetextlab-patch-profile", "profile_version": 1,
                   "patches": [{"offset": "0x200", "original_hex": "4D 5A", "replacement_hex": "4D 5A"}]}
        with self.assertRaisesRegex(lab.ExeTextLabError, "不可與來源"):
            lab.apply_patch_profile(self.source, profile, self.source)

    def test_profile_round_trip(self):
        profile = {"format": "exetextlab-patch-profile", "profile_version": 1,
                   "patches": [{"offset": "0x200", "original_hex": "4D 5A", "replacement_hex": "4D 5A"}]}
        p = self.root / "profile.json"
        p.write_text(json.dumps(profile), encoding="utf-8")
        self.assertEqual(lab.load_patch_profile(p)["profile_version"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
