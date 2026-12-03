#!/usr/bin/env python3
"""Tmr-Hiro GBK Patcher: narrowly scoped, signature-based patcher for Tmr-Hiro ADV System PE32 EXEs.

The patcher changes only:
  1) the engine's CreateFontA lfCharSet argument (SHIFTJIS_CHARSET 0x80 -> GB2312_CHARSET 0x86)
  2) five known CP932 punctuation constants in the TWB_AUTO/TWB_CLOSE table.

It deliberately does NOT alter the ACP/OEMCP code-page resolver, script text, names,
Dialog resources, StringTable resources, or any game-specific strings.
Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

APP_NAME = "Tmr-Hiro GBK Patcher"
APP_VERSION = "0.1.0"

# Stable engine instruction shape shared by the repository's four Japanese samples.
# The rel32 CALL operand is intentionally wildcarded and is validated by its target.
CODEPAGE_CALL_PREFIX = bytes.fromhex("E8")
CODEPAGE_CALL_SUFFIX = bytes.fromhex("8B D8 59 3B 1D")
CODEPAGE_ROUTINE_PREFIX = bytes.fromhex("8B 44 24 04 83 25")

# Exact 12-byte padded engine tags, followed by the 12-byte TWB_CLOSE tag.
TWB_TABLE_MARKER = b"TWB_AUTO\x00\x00\x00\x00TWB_CLOSE\x00\x00\x00"
TWB_TABLE_SENTINEL = bytes.fromhex("78 00 00 00")

# CP932 -> GBK bytes confirmed in the engine's aligned 32-bit TWB punctuation table.
PUNCTUATION_MAP: dict[bytes, bytes] = {
    bytes.fromhex("81 40"): bytes.fromhex("A1 A1"),  # ideographic space
    bytes.fromhex("81 69"): bytes.fromhex("A3 A8"),  # fullwidth left parenthesis
    bytes.fromhex("81 75"): bytes.fromhex("A1 B8"),  # fullwidth left double quote
    bytes.fromhex("81 6A"): bytes.fromhex("A3 A9"),  # fullwidth right parenthesis
    bytes.fromhex("81 76"): bytes.fromhex("A1 B9"),  # fullwidth right double quote
}

FONT_ARG_PREFIX = bytes.fromhex("8B 46 78 57 6A 01 6A 04 6A 00 6A 00 68")
FONT_ARG_SUFFIX = bytes.fromhex(
    "00 00 00 6A 00 6A 00 6A 00 8B CB 50 6A 00 6A 00 D1 F9 51 53 FF 15"
)


class PatcherError(Exception):
    """Expected parsing, identification, or safety error."""


@dataclass(frozen=True)
class Section:
    name: str
    virtual_size: int
    virtual_address: int
    raw_size: int
    raw_offset: int
    characteristics: int

    @property
    def executable(self) -> bool:
        return bool(self.characteristics & 0x20000000)


@dataclass(frozen=True)
class Patch:
    file_offset: int
    original: bytes
    replacement: bytes
    description: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "file_offset": f"0x{self.file_offset:X}",
            "original_hex": self.original.hex(" ").upper(),
            "replacement_hex": self.replacement.hex(" ").upper(),
            "description": self.description,
        }


@dataclass
class PEImage:
    data: bytes
    machine: int
    is_pe32_plus: bool
    image_base: int
    sections: list[Section]
    import_rva: int
    import_size: int

    @classmethod
    def parse(cls, data: bytes) -> "PEImage":
        if len(data) < 0x40 or data[:2] != b"MZ":
            raise PatcherError("不是有效的 Windows PE 執行檔（缺少 MZ 標頭）。")
        pe_offset = _u32(data, 0x3C)
        if pe_offset + 24 > len(data) or data[pe_offset:pe_offset + 4] != b"PE\x00\x00":
            raise PatcherError("PE 標頭無效或超出檔案範圍。")
        machine = _u16(data, pe_offset + 4)
        section_count = _u16(data, pe_offset + 6)
        optional_size = _u16(data, pe_offset + 20)
        optional = pe_offset + 24
        if optional + optional_size > len(data):
            raise PatcherError("Optional Header 超出檔案範圍。")
        magic = _u16(data, optional)
        if magic not in (0x10B, 0x20B):
            raise PatcherError(f"不支援的 PE Optional Header：0x{magic:X}")
        is_plus = magic == 0x20B
        image_base = _u64(data, optional + 24) if is_plus else _u32(data, optional + 28)
        directory_offset = optional + (112 if is_plus else 96)
        if directory_offset + 16 > optional + optional_size:
            raise PatcherError("PE Data Directory 不完整。")
        import_rva = _u32(data, directory_offset + 8)
        import_size = _u32(data, directory_offset + 12)
        section_table = optional + optional_size
        if section_table + section_count * 40 > len(data):
            raise PatcherError("Section Table 超出檔案範圍。")
        sections: list[Section] = []
        for index in range(section_count):
            offset = section_table + index * 40
            name = data[offset:offset + 8].split(b"\x00", 1)[0].decode("ascii", errors="replace")
            sections.append(Section(
                name=name,
                virtual_size=_u32(data, offset + 8),
                virtual_address=_u32(data, offset + 12),
                raw_size=_u32(data, offset + 16),
                raw_offset=_u32(data, offset + 20),
                characteristics=_u32(data, offset + 36),
            ))
        return cls(data, machine, is_plus, image_base, sections, import_rva, import_size)

    def rva_to_offset(self, rva: int, size: int = 1) -> int:
        for section in self.sections:
            span = max(section.virtual_size, section.raw_size)
            if section.virtual_address <= rva and rva + size <= section.virtual_address + span:
                delta = rva - section.virtual_address
                if delta + size > section.raw_size:
                    raise PatcherError(f"RVA 0x{rva:X} 位於未寫入檔案的區段尾端。")
                offset = section.raw_offset + delta
                if offset < 0 or offset + size > len(self.data):
                    raise PatcherError(f"RVA 0x{rva:X} 對應的檔案位置超出範圍。")
                return offset
        if rva < len(self.data) and rva + size <= len(self.data):
            return rva
        raise PatcherError(f"找不到 RVA 0x{rva:X} 對應的檔案位置。")

    def executable_sections(self) -> list[Section]:
        return [s for s in self.sections if s.executable and s.raw_size]

    def find_import_iat(self, wanted_dll: str, wanted_name: str) -> int:
        if not self.import_rva or not self.import_size:
            raise PatcherError("PE 沒有 Import Directory。")
        if self.is_pe32_plus:
            raise PatcherError("目前僅支援 PE32 x86 引擎版本。")
        directory_offset = self.rva_to_offset(self.import_rva, min(self.import_size, 20))
        wanted_dll = wanted_dll.upper()
        for index in range(min(self.import_size // 20 + 1, 4096)):
            desc = directory_offset + index * 20
            if desc + 20 > len(self.data):
                break
            original_thunk = _u32(self.data, desc)
            name_rva = _u32(self.data, desc + 12)
            first_thunk = _u32(self.data, desc + 16)
            if not (original_thunk or name_rva or first_thunk):
                break
            dll_offset = self.rva_to_offset(name_rva)
            dll_name = _read_c_string(self.data, dll_offset, 260).decode("ascii", errors="replace").upper()
            if dll_name != wanted_dll:
                continue
            lookup_rva = original_thunk or first_thunk
            lookup_offset = self.rva_to_offset(lookup_rva, 4)
            for thunk_index in range(8192):
                thunk_at = lookup_offset + thunk_index * 4
                if thunk_at + 4 > len(self.data):
                    break
                value = _u32(self.data, thunk_at)
                if value == 0:
                    break
                if value & 0x80000000:
                    continue
                name_offset = self.rva_to_offset(value, 3)
                api_name = _read_c_string(self.data, name_offset + 2, 512).decode("ascii", errors="replace")
                if api_name == wanted_name:
                    return first_thunk + thunk_index * 4
        raise PatcherError(f"找不到匯入 API：{wanted_dll}!{wanted_name}")

    def absolute_iat_call_sites(self, iat_rva: int) -> list[int]:
        iat_va = self.image_base + iat_rva
        encoded = b"\xFF\x15" + struct.pack("<I", iat_va & 0xFFFFFFFF)
        hits: list[int] = []
        for section in self.executable_sections():
            start = section.raw_offset
            end = start + section.raw_size
            cursor = start
            while True:
                found = self.data.find(encoded, cursor, end)
                if found < 0:
                    break
                hits.append(found)
                cursor = found + 1
        return hits


def _u16(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 2 > len(data):
        raise PatcherError(f"WORD 讀取越界：0x{offset:X}")
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 4 > len(data):
        raise PatcherError(f"DWORD 讀取越界：0x{offset:X}")
    return struct.unpack_from("<I", data, offset)[0]


def _u64(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 8 > len(data):
        raise PatcherError(f"QWORD 讀取越界：0x{offset:X}")
    return struct.unpack_from("<Q", data, offset)[0]


def _read_c_string(data: bytes, offset: int, maximum: int) -> bytes:
    if offset < 0 or offset >= len(data):
        raise PatcherError("字串 RVA 超出檔案範圍。")
    end = data.find(b"\x00", offset, min(len(data), offset + maximum))
    if end < 0:
        raise PatcherError("PE 匯入字串沒有有效的 NUL 結尾。")
    return data[offset:end]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _find_codepage_resolver(pe: PEImage) -> dict[str, Any]:
    if pe.machine != 0x14C or pe.is_pe32_plus:
        raise PatcherError("Tmr-Hiro GBK Patcher 0.1.0 僅支援 PE32 x86。")
    get_acp = pe.find_import_iat("KERNEL32.DLL", "GetACP")
    get_oemcp = pe.find_import_iat("KERNEL32.DLL", "GetOEMCP")
    # Ensure the engine's conversion API family is present before accepting the signature.
    for api in ("MultiByteToWideChar", "WideCharToMultiByte", "GetCPInfo"):
        pe.find_import_iat("KERNEL32.DLL", api)
    call_signature_len = 1 + 4 + len(CODEPAGE_CALL_SUFFIX)
    hits: list[tuple[int, int]] = []
    for section in pe.executable_sections():
        start = section.raw_offset
        end = start + section.raw_size
        cursor = start
        while True:
            call_at = pe.data.find(CODEPAGE_CALL_PREFIX, cursor, end)
            if call_at < 0 or call_at + call_signature_len > end:
                break
            if pe.data[call_at + 5:call_at + call_signature_len] == CODEPAGE_CALL_SUFFIX:
                rel = struct.unpack_from("<i", pe.data, call_at + 1)[0]
                call_rva = section.virtual_address + (call_at - section.raw_offset)
                target_rva = call_rva + 5 + rel
                hits.append((call_at, target_rva))
            cursor = call_at + 1
    if len(hits) != 1:
        raise PatcherError(f"引擎代碼頁解析呼叫特徵命中 {len(hits)} 次；必須恰好命中一次，已停止。")
    call_offset, target_rva = hits[0]
    target_offset = pe.rva_to_offset(target_rva, 64)
    routine = pe.data[target_offset:target_offset + 0x90]
    if not routine.startswith(CODEPAGE_ROUTINE_PREFIX):
        raise PatcherError("代碼頁解析函式開頭不符合已知引擎版本，拒絕套用。")
    oem_va = struct.pack("<I", (pe.image_base + get_oemcp) & 0xFFFFFFFF)
    acp_va = struct.pack("<I", (pe.image_base + get_acp) & 0xFFFFFFFF)
    oem_thunk = b"\xFF\x25" + oem_va
    acp_thunk = b"\xFF\x25" + acp_va
    if oem_thunk not in routine[:0x60] or acp_thunk not in routine[:0x80]:
        raise PatcherError("代碼頁解析函式未同時參照 GetOEMCP／GetACP，拒絕套用。")
    # The CP932-to-LCID mapping tail is part of this engine routine; verify its signature,
    # but never patch it. The sequence starts after the cached CP query helper.
    if bytes.fromhex("2D A4 03 00 00") not in routine:
        raise PatcherError("代碼頁解析函式缺少 CP932 對應流程，拒絕套用。")
    return {
        "call_file_offset": call_offset,
        "call_rva": _offset_to_rva(pe, call_offset),
        "target_rva": target_rva,
        "target_file_offset": target_offset,
        "protected_length": 0x90,
        "get_acp_iat_rva": get_acp,
        "get_oemcp_iat_rva": get_oemcp,
        "routine_sha256": sha256_bytes(routine),
    }


def _offset_to_rva(pe: PEImage, file_offset: int) -> int:
    for section in pe.sections:
        if section.raw_offset <= file_offset < section.raw_offset + section.raw_size:
            return section.virtual_address + file_offset - section.raw_offset
    return file_offset


def _locate_font_charset(pe: PEImage) -> dict[str, Any]:
    create_font_iat = pe.find_import_iat("GDI32.DLL", "CreateFontA")
    sites = pe.absolute_iat_call_sites(create_font_iat)
    if len(sites) != 1:
        raise PatcherError(f"CreateFontA 呼叫位置命中 {len(sites)} 次；必須恰好命中一次，已停止。")
    call_offset = sites[0]
    call_rva = _offset_to_rva(pe, call_offset)
    # The known constructor argument sequence ends directly at FF 15 <CreateFontA IAT VA>.
    pattern_start = call_offset - (len(FONT_ARG_PREFIX) + 1 + len(FONT_ARG_SUFFIX) - 2)
    if pattern_start < 0:
        raise PatcherError("CreateFontA 呼叫前的參數區超出檔案範圍。")
    expected_iat = struct.pack("<I", (pe.image_base + create_font_iat) & 0xFFFFFFFF)
    pattern = FONT_ARG_PREFIX + b"\x80" + FONT_ARG_SUFFIX + expected_iat
    actual = pe.data[pattern_start:pattern_start + len(pattern)]
    if actual != pattern:
        # A previously patched 0x86 charset is also accepted for idempotency checks.
        patched_pattern = FONT_ARG_PREFIX + b"\x86" + FONT_ARG_SUFFIX + expected_iat
        if actual != patched_pattern:
            raise PatcherError("CreateFontA 參數排列不符合已知引擎特徵，拒絕修改。")
        charset = 0x86
    else:
        charset = 0x80
    charset_offset = pattern_start + len(FONT_ARG_PREFIX)
    return {
        "call_file_offset": call_offset,
        "call_rva": call_rva,
        "charset_file_offset": charset_offset,
        "charset_rva": _offset_to_rva(pe, charset_offset),
        "charset_value": charset,
        "create_font_iat_rva": create_font_iat,
        "pattern_start": pattern_start,
        "pattern_length": len(pattern),
    }


def _locate_twb_table(pe: PEImage) -> dict[str, Any]:
    marker_hits: list[int] = []
    cursor = 0
    while True:
        pos = pe.data.find(TWB_TABLE_MARKER, cursor)
        if pos < 0:
            break
        marker_hits.append(pos)
        cursor = pos + 1
    if len(marker_hits) != 1:
        raise PatcherError(f"TWB_AUTO/TWB_CLOSE 表格標記命中 {len(marker_hits)} 次；必須恰好命中一次，已停止。")
    marker_offset = marker_hits[0]
    table_offset = marker_offset + len(TWB_TABLE_MARKER)
    if pe.data[table_offset:table_offset + 4] not in (bytes.fromhex("81 40 00 00"), bytes.fromhex("A1 A1 00 00")):
        raise PatcherError("TWB 標點表起始值不符已知引擎版本，拒絕修改。")
    # The table consists of 4-byte slots and ends at the engine's 'x' sentinel.
    sentinel_offset = -1
    maximum = min(len(pe.data), table_offset + 4 * 64)
    for offset in range(table_offset, maximum - 3, 4):
        if pe.data[offset:offset + 4] == TWB_TABLE_SENTINEL:
            sentinel_offset = offset
            break
    if sentinel_offset < 0:
        raise PatcherError("找不到 TWB 標點表結尾標記，拒絕修改。")
    slot_count = (sentinel_offset - table_offset) // 4
    if slot_count < 16:
        raise PatcherError(f"TWB 標點表長度異常（{slot_count} slots），拒絕修改。")
    slots: dict[bytes, list[int]] = {key: [] for key in PUNCTUATION_MAP}
    for offset in range(table_offset, sentinel_offset, 4):
        value = pe.data[offset:offset + 4]
        if value[2:] != b"\x00\x00":
            continue
        pair = value[:2]
        if pair in slots:
            slots[pair].append(offset)
        # Already-converted entries are tracked by reverse lookup.
        for old, new in PUNCTUATION_MAP.items():
            if pair == new:
                slots.setdefault(b"converted:" + old, []).append(offset)
    missing = [old.hex(" ").upper() for old in PUNCTUATION_MAP if not slots.get(old) and not slots.get(b"converted:" + old)]
    duplicate = [old.hex(" ").upper() for old in PUNCTUATION_MAP if len(slots.get(old, [])) + len(slots.get(b"converted:" + old, [])) > 1]
    if missing:
        raise PatcherError("TWB 標點表缺少必要項目：" + ", ".join(missing))
    if duplicate:
        raise PatcherError("TWB 標點表必要項目重複：" + ", ".join(duplicate))
    return {
        "marker_file_offset": marker_offset,
        "table_file_offset": table_offset,
        "sentinel_file_offset": sentinel_offset,
        "slot_count": slot_count,
        "entries": {
            old.hex(" ").upper(): {
                "new_hex": new.hex(" ").upper(),
                "old_file_offset": slots[old][0] if slots.get(old) else None,
                "converted_file_offset": slots.get(b"converted:" + old, [None])[0],
            }
            for old, new in PUNCTUATION_MAP.items()
        },
    }


def analyze_bytes(data: bytes, source_name: str = "<memory>") -> dict[str, Any]:
    pe = PEImage.parse(data)
    if pe.machine != 0x14C or pe.is_pe32_plus:
        raise PatcherError("只支援 Tmr-Hiro ADV System PE32 x86 EXE。")
    resolver = _find_codepage_resolver(pe)
    font = _locate_font_charset(pe)
    table = _locate_twb_table(pe)
    planned: list[Patch] = []
    if font["charset_value"] == 0x80:
        planned.append(Patch(font["charset_file_offset"], b"\x80", b"\x86", "字型字元集：SHIFTJIS_CHARSET 0x80 → GB2312_CHARSET 0x86"))
    for old_hex, info in table["entries"].items():
        if info["old_file_offset"] is not None:
            old = bytes.fromhex(old_hex)
            new = bytes.fromhex(info["new_hex"])
            planned.append(Patch(info["old_file_offset"], old, new, f"TWB 標點：{old.hex(' ').upper()} → {new.hex(' ').upper()}"))
    planned.sort(key=lambda patch: patch.file_offset)
    for left, right in zip(planned, planned[1:]):
        if left.file_offset + len(left.original) > right.file_offset:
            raise PatcherError("修補區間重疊，拒絕修改。")
    resolver_start = resolver["target_file_offset"]
    resolver_end = resolver_start + resolver["protected_length"]
    if any(p.file_offset < resolver_end and p.file_offset + len(p.original) > resolver_start for p in planned):
        raise PatcherError("候選修補區間與 ACP／OEMCP 解析函式重疊，拒絕修改。")
    if not planned:
        status = "already_gbk"
    else:
        status = "needs_patch"
    return {
        "tool": APP_NAME,
        "version": APP_VERSION,
        "source": source_name,
        "file_size": len(data),
        "sha256": sha256_bytes(data),
        "engine": {
            "identified": True,
            "architecture": "PE32 x86",
            "image_base": f"0x{pe.image_base:X}",
            "sections": [asdict(section) for section in pe.sections],
        },
        "codepage_resolver": {
            "found": True,
            "call_rva": f"0x{resolver['call_rva']:X}",
            "function_rva": f"0x{resolver['target_rva']:X}",
            "protected_length": resolver["protected_length"],
            "routine_sha256": resolver["routine_sha256"],
            "get_acp_iat_rva": f"0x{resolver['get_acp_iat_rva']:X}",
            "get_oemcp_iat_rva": f"0x{resolver['get_oemcp_iat_rva']:X}",
            "modified": False,
        },
        "font_charset": {
            "call_rva": f"0x{font['call_rva']:X}",
            "charset_rva": f"0x{font['charset_rva']:X}",
            "current": f"0x{font['charset_value']:02X}",
            "target": "0x86",
            "already_gbk": font["charset_value"] == 0x86,
        },
        "twb_punctuation_table": {
            "marker_file_offset": f"0x{table['marker_file_offset']:X}",
            "table_file_offset": f"0x{table['table_file_offset']:X}",
            "slot_count": table["slot_count"],
            "entries": table["entries"],
        },
        "status": status,
        "patch_count": len(planned),
        "patches": [patch.as_dict() for patch in planned],
        "scope_notice": "僅修正引擎字型字元集與 TWB 標點表；不修改 ACP/OEMCP 解析函式、遊戲文字、人名、對話資源或 Dialog。",
    }


def analyze_file(path: Path | str) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise PatcherError(f"找不到 EXE：{source}")
    return analyze_bytes(source.read_bytes(), str(source))


def _apply_report(data: bytes, report: dict[str, Any]) -> bytes:
    result = bytearray(data)
    for item in report["patches"]:
        offset = int(item["file_offset"], 16)
        original = bytes.fromhex(item["original_hex"])
        replacement = bytes.fromhex(item["replacement_hex"])
        if result[offset:offset + len(original)] != original:
            raise PatcherError(f"原始位元組驗證失敗：{item['file_offset']}；已中止全部修改。")
        if len(original) != len(replacement):
            raise PatcherError("內部錯誤：修補長度不一致。")
        result[offset:offset + len(original)] = replacement
    if len(result) != len(data):
        raise PatcherError("內部錯誤：修補後檔案長度改變。")
    return bytes(result)


def patch_file(source_path: Path | str, output_path: Path | str | None = None) -> tuple[Path, dict[str, Any]]:
    source = Path(source_path).expanduser().resolve()
    if not source.is_file():
        raise PatcherError(f"找不到來源 EXE：{source}")
    output = Path(output_path).expanduser().resolve() if output_path else source.with_name(source.stem + "_GBK.exe")
    if source == output:
        raise PatcherError("輸出路徑不可與來源 EXE 相同。")
    if output.exists():
        raise PatcherError(f"輸出檔已存在，拒絕覆蓋：{output}")
    original = source.read_bytes()
    report = analyze_bytes(original, str(source))
    if report["status"] == "already_gbk":
        raise PatcherError("此 EXE 已具有本工具支援的 GBK 引擎修改，不需要重複修補。")
    patched = _apply_report(original, report)
    # Re-identify the result. The patcher must reach the fully-patched/idempotent state.
    after = analyze_bytes(patched, str(output))
    if after["status"] != "already_gbk" or after["patch_count"] != 0:
        raise PatcherError("修補後驗證失敗：輸出仍存在未完成的引擎 GBK 修改。")
    # The code-page resolver must remain byte-for-byte unchanged.
    resolver = _find_codepage_resolver(PEImage.parse(original))
    start = resolver["target_file_offset"]
    end = start + resolver["protected_length"]
    if original[start:end] != patched[start:end]:
        raise PatcherError("安全驗證失敗：ACP／OEMCP 解析函式內容發生變化。")
    output.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(output, flags, 0o666)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(patched)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        try:
            output.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    report["output"] = str(output)
    report["output_sha256"] = sha256_bytes(patched)
    report["output_size"] = len(patched)
    report["post_patch_status"] = after["status"]
    report["resolver_unchanged"] = True
    report["length_unchanged"] = len(original) == len(patched)
    return output, report


def _write_json(report: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Tmr-Hiro ADV System 專用 GBK 引擎修補器")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect_parser = sub.add_parser("inspect", help="檢查 EXE 是否符合已知 Tmr-Hiro 引擎特徵")
    inspect_parser.add_argument("input", type=Path)
    inspect_parser.add_argument("--json", type=Path, default=None, help="另存分析 JSON")
    patch_parser = sub.add_parser("patch", help="修補並另存 GBK 版 EXE")
    patch_parser.add_argument("input", type=Path)
    patch_parser.add_argument("output", type=Path, nargs="?", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_console()
    args = build_parser().parse_args(argv)
    try:
        if args.command == "inspect":
            report = analyze_file(args.input)
            if args.json:
                _write_json(report, args.json.expanduser().resolve())
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        output, report = patch_file(args.input, args.output)
        print(f"[PASS] GBK 版 EXE 已輸出：{output}")
        print(f"[INFO] 修改項目：{report['patch_count']}；檔案大小不變：{report['length_unchanged']}")
        print(f"[INFO] ACP／OEMCP 解析函式原封不動：{report['resolver_unchanged']}")
        print(f"[INFO] SHA-256：{report['output_sha256']}")
        return 0
    except (PatcherError, OSError, ValueError, struct.error) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
