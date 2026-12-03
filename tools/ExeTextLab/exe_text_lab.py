#!/usr/bin/env python3
"""ExeTextLab: inspect PE files, extract text resources, and apply verified byte patches.

Standard-library only. The analyzer never modifies its input. Patch profiles require
an exact original byte sequence and are applied transactionally to a new output file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

APP_NAME = "ExeTextLab"
APP_VERSION = "0.1.0"
DEFAULT_ENCODINGS = ("cp932", "gbk", "big5")
RESOURCE_TYPE_NAMES = {
    1: "CURSOR", 2: "BITMAP", 3: "ICON", 4: "MENU", 5: "DIALOG",
    6: "STRING", 7: "FONTDIR", 8: "FONT", 9: "ACCELERATOR",
    10: "RCDATA", 11: "MESSAGETABLE", 12: "GROUP_CURSOR",
    14: "GROUP_ICON", 16: "VERSION", 17: "DLGINCLUDE", 19: "PLUGPLAY",
    20: "VXD", 21: "ANICURSOR", 22: "ANIICON", 23: "HTML", 24: "MANIFEST",
}


class ExeTextLabError(Exception):
    """Expected input, format, or validation error."""


def _u16(data: bytes | bytearray | memoryview, offset: int) -> int:
    if offset < 0 or offset + 2 > len(data):
        raise ExeTextLabError(f"WORD 讀取超出檔案範圍：0x{offset:X}")
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data: bytes | bytearray | memoryview, offset: int) -> int:
    if offset < 0 or offset + 4 > len(data):
        raise ExeTextLabError(f"DWORD 讀取超出檔案範圍：0x{offset:X}")
    return struct.unpack_from("<I", data, offset)[0]


def _i16(data: bytes | bytearray | memoryview, offset: int) -> int:
    if offset < 0 or offset + 2 > len(data):
        raise ExeTextLabError(f"SHORT 讀取超出檔案範圍：0x{offset:X}")
    return struct.unpack_from("<h", data, offset)[0]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def _printable_text(text: str) -> bool:
    if not text or len(text) < 2:
        return False
    visible = sum(1 for c in text if c.isprintable() or c in "\r\n\t")
    return visible / max(1, len(text)) >= 0.94


def _common_text_char(c: str, *, western_only: bool = False) -> bool:
    code = ord(c)
    if c in "\r\n\t" or 0x20 <= code <= 0x7E:
        return True
    if western_only:
        return 0xA0 <= code <= 0x024F
    # Common scripts and punctuation used by Japanese, Traditional/Simplified
    # Chinese, Korean, and Western-language Windows applications.
    return (
        0x00A0 <= code <= 0x024F
        or 0x0370 <= code <= 0x03FF
        or 0x2000 <= code <= 0x206F
        or 0x20A0 <= code <= 0x20CF
        or 0x2100 <= code <= 0x214F
        or 0x2E80 <= code <= 0x2EFF
        or 0x2F00 <= code <= 0x2FDF
        or 0x3000 <= code <= 0x303F
        or 0x3040 <= code <= 0x30FF
        or 0x3100 <= code <= 0x312F
        or 0x31A0 <= code <= 0x31BF
        or 0x3400 <= code <= 0x4DBF
        or 0x4E00 <= code <= 0x9FFF
        or 0xAC00 <= code <= 0xD7AF
        or 0xF900 <= code <= 0xFAFF
        or 0xFF00 <= code <= 0xFFEF
        or 0x20000 <= code <= 0x2FA1F
    )


_COMMON_HAN = set(
    "的一是在不了有和人這中大為上個國我以要他時來用們生到作地於出就分對成會可主發年動同工也能下過子說產種面而方後多定行學法所民得經十三之進著等部度家電力裡如水化高自二理起小物現實加量都兩體制機當使點從業本去把性好應開它合還因由其然前外天政四日那社義事平形相全表間樣與關各重新線內數正心反你明看原又麼利比或但質氣第向道命此變條只沒結解問意建月公無系軍很情者最立代想已通並提直題黨程展五果料象員革位入常文總次品式活設及管特件長求老頭基資邊流路級少圖山統接知較將組見計別她手角期根論運農指幾九區強放決西被幹做必戰先回則任取據處隊南給色光門即保治北造百規熱領七海口東導器壓志世金增爭濟階油思術極交受聯什認六共權收證改清己美再採轉更單風切打白教速花帶安場身車例真務具萬每目至達走積示議聲報完類八離華名確才科張信馬節話米整空元況今集溫傳土許步群廣石記需段研界拉林律叫且究觀越織裝影算低持音眾書布復容兒須際商非驗連斷深難近礦千週委素技備半辦青省列習響約支般史感勞便團往酸歷市克何除消構府稱太准精值號率族維選標寫存候毛親快效斯院查江型眼王按格養易置派層片始卻專狀育廠京識適屬圓包火住調滿縣局照參紅細引聽該鐵價嚴龍飛简体这为个们来时说发后过还对开关学会种国从业现点无实应当里长东经动面进着与产这将还她问题设定启动显示图像缩略窗口分辨率确认完成返回下一个选择是否请注意操作保存失败错误成功取消关闭输入名称角色背景测试全屏系统画面类型处理方式使用切换效果"
)


def _has_text_signal(text: str, encoding: str = "", raw: bytes = b"", terminated: bool = False) -> bool:
    """Conservative text heuristic; raw scans require a NUL-terminated run."""
    if not terminated or not _printable_text(text):
        return False
    enc = encoding.lower().replace("-", "")
    letters = sum(1 for c in text if unicodedata.category(c)[0] in "LN")
    # The JP2-style dynamic name markers are short (e.g. fullwidth dollar + Greek letter).
    # Retain these deliberate tokens even though they are shorter than prose strings.
    if len(text) == 2 and text[0] in "＄$%" and (text[1].isalpha() or text[1].isdigit()):
        return True
    if enc == "cp1252":
        if len(text) < 6 or letters < 4 or letters / max(1, len(text)) < 0.62:
            return False
        return all(_common_text_char(c, western_only=True) for c in text)
    if enc == "ascii":
        return len(text) >= 4 and letters >= 3
    if enc == "cp932":
        kana = sum(1 for c in text if 0x3040 <= ord(c) <= 0x30FF)
        han = sum(1 for c in text if 0x4E00 <= ord(c) <= 0x9FFF)
        common = sum(1 for c in text if c in _COMMON_HAN)
        # Japanese prose normally contains kana; kanji-heavy labels need a longer run.
        return (kana >= 1 and letters >= 4) or (han >= 4 and common >= 3 and len(text) >= 6)
    if enc in {"gbk", "big5"}:
        han = sum(1 for c in text if 0x4E00 <= ord(c) <= 0x9FFF)
        common = sum(1 for c in text if c in _COMMON_HAN)
        return han >= 3 and common >= 2 and common / max(1, han) >= 0.35
    if enc in {"utf16le", "utf16be"}:
        if len(text) < 4:
            return False
        # Reject byte-paired ANSI strings misread as UTF-16 (for example, "GenuineIntel").
        paired_ascii = sum(1 for i in range(0, len(raw) - 1, 2)
                           if 0x20 <= raw[i] <= 0x7E and 0x20 <= raw[i + 1] <= 0x7E)
        if paired_ascii / max(1, len(raw) // 2) > 0.55:
            return False
        han_chars = [c for c in text if 0x4E00 <= ord(c) <= 0x9FFF]
        han = len(han_chars)
        common_han = sum(1 for c in han_chars if c in _COMMON_HAN)
        kana = sum(1 for c in text if 0x3040 <= ord(c) <= 0x30FF)
        # Also accept true UTF-16 ASCII/Latin strings (many PE metadata values),
        # but only if one byte lane is mostly NUL as real UTF-16 usually is.
        latin = sum(1 for c in text if ord(c) < 0x250 and c.isprintable())
        pairs = [raw[i:i + 2] for i in range(0, len(raw) - 1, 2)]
        if enc == "utf16le":
            zero_lane = sum(1 for a, b in pairs if 0x20 <= a <= 0x7E and b == 0) / max(1, len(pairs))
        else:
            zero_lane = sum(1 for a, b in pairs if a == 0 and 0x20 <= b <= 0x7E) / max(1, len(pairs))
        return (han >= 3 and common_han >= 3 and common_han / max(1, han) >= 0.5) or kana >= 2 or (latin >= 4 and zero_lane >= 0.65)
    return False


@dataclass
class Section:
    name: str
    virtual_address: int
    virtual_size: int
    raw_offset: int
    raw_size: int
    characteristics: int

    @property
    def executable(self) -> bool:
        return bool(self.characteristics & 0x20000000)

    @property
    def readable(self) -> bool:
        return bool(self.characteristics & 0x40000000)

    @property
    def writable(self) -> bool:
        return bool(self.characteristics & 0x80000000)


class PEImage:
    """Small defensive PE32/PE32+ reader; does not load or execute the image."""

    def __init__(self, data: bytes):
        self.data = data
        if len(data) < 0x40 or data[:2] != b"MZ":
            raise ExeTextLabError("不是有效的 MZ/PE 執行檔。")
        self.pe_offset = _u32(data, 0x3C)
        if self.pe_offset + 24 > len(data) or data[self.pe_offset:self.pe_offset + 4] != b"PE\0\0":
            raise ExeTextLabError("找不到有效的 PE\0\0 標記。")
        coff = self.pe_offset + 4
        self.machine = _u16(data, coff)
        self.section_count = _u16(data, coff + 2)
        self.timestamp = _u32(data, coff + 4)
        self.optional_size = _u16(data, coff + 16)
        self.optional_offset = coff + 20

        # Validate the complete declared Optional Header before reading fields from it.
        # Otherwise a truncated PE32/PE32+ file can leak struct.error from unpack_from().
        if self.optional_size < 2:
            raise ExeTextLabError("PE Optional Header 長度不足，無法讀取 Magic 欄位。")
        optional_end = self.optional_offset + self.optional_size
        if optional_end > len(data):
            raise ExeTextLabError("Optional Header 超出檔案範圍。")

        self.optional_magic = _u16(data, self.optional_offset)
        if self.optional_magic == 0x10B:
            self.pe_kind = "PE32"
            minimum_optional_size = 96  # through NumberOfRvaAndSizes
            self.image_base = None  # assigned after the complete minimum-size check
            self.directory_offset = self.optional_offset + 96
            self.directory_count_offset = self.optional_offset + 92
        elif self.optional_magic == 0x20B:
            self.pe_kind = "PE32+"
            minimum_optional_size = 112  # through NumberOfRvaAndSizes
            self.image_base = None
            self.directory_offset = self.optional_offset + 112
            self.directory_count_offset = self.optional_offset + 108
        else:
            raise ExeTextLabError(f"不支援的 Optional Header Magic：0x{self.optional_magic:X}")

        if self.optional_size < minimum_optional_size:
            raise ExeTextLabError(
                "PE Optional Header 長度不足："
                f"目前 {self.optional_size} bytes，至少需要 {minimum_optional_size} bytes。"
            )

        if self.pe_kind == "PE32":
            self.image_base = _u32(data, self.optional_offset + 28)
        else:
            self.image_base = struct.unpack_from("<Q", data, self.optional_offset + 24)[0]

        self.entry_point = _u32(data, self.optional_offset + 16)
        self.subsystem = _u16(data, self.optional_offset + 68)
        n_dirs = _u32(data, self.directory_count_offset)
        self.directories: list[tuple[int, int]] = []
        max_dirs = min(n_dirs, max(0, (optional_end - self.directory_offset) // 8))
        for i in range(max_dirs):
            self.directories.append((_u32(data, self.directory_offset + i * 8), _u32(data, self.directory_offset + i * 8 + 4)))
        section_table = optional_end
        if section_table + self.section_count * 40 > len(data):
            raise ExeTextLabError("Section Table 超出檔案範圍。")
        self.sections: list[Section] = []
        for i in range(self.section_count):
            p = section_table + i * 40
            raw_name = data[p:p + 8].split(b"\0", 1)[0]
            name = raw_name.decode("ascii", errors="replace")
            self.sections.append(Section(
                name=name,
                virtual_size=_u32(data, p + 8),
                virtual_address=_u32(data, p + 12),
                raw_size=_u32(data, p + 16),
                raw_offset=_u32(data, p + 20),
                characteristics=_u32(data, p + 36),
            ))
            sec = self.sections[-1]
            if sec.raw_size and (sec.raw_offset > len(data) or sec.raw_offset + sec.raw_size > len(data)):
                raise ExeTextLabError(f"Section {name} 的 raw data 超出檔案範圍。")

    def rva_to_offset(self, rva: int) -> int | None:
        if rva < 0:
            return None
        for sec in self.sections:
            span = max(sec.virtual_size, sec.raw_size)
            if sec.virtual_address <= rva < sec.virtual_address + span:
                delta = rva - sec.virtual_address
                if delta >= sec.raw_size:
                    return None
                offset = sec.raw_offset + delta
                return offset if offset < len(self.data) else None
        # Header RVAs can map directly when they lie before the section table.
        if rva < min((s.raw_offset for s in self.sections), default=len(self.data)) and rva < len(self.data):
            return rva
        return None

    def directory(self, index: int) -> tuple[int, int]:
        if index < len(self.directories):
            return self.directories[index]
        return (0, 0)

    def info(self) -> dict[str, Any]:
        return {
            "format": self.pe_kind,
            "machine": f"0x{self.machine:04X}",
            "section_count": self.section_count,
            "timestamp": f"0x{self.timestamp:08X}",
            "entry_point_rva": f"0x{self.entry_point:X}",
            "image_base": f"0x{self.image_base:X}",
            "subsystem": self.subsystem,
            "sections": [asdict(s) | {"executable": s.executable, "readable": s.readable, "writable": s.writable} for s in self.sections],
            "resource_directory": {"rva": f"0x{self.directory(2)[0]:X}", "size": self.directory(2)[1]},
        }


def _resource_key(data: bytes, root_off: int, entry_off: int) -> str:
    value = _u32(data, entry_off)
    if value & 0x80000000:
        name_off = root_off + (value & 0x7FFFFFFF)
        count = _u16(data, name_off)
        if count > 4096 or name_off + 2 + count * 2 > len(data):
            raise ExeTextLabError("Resource 名稱字串長度不合理。")
        return data[name_off + 2:name_off + 2 + count * 2].decode("utf-16le", errors="replace")
    return str(value & 0xFFFF)


def enumerate_resources(pe: PEImage) -> list[dict[str, Any]]:
    rva, size = pe.directory(2)
    root = pe.rva_to_offset(rva) if rva else None
    if not rva or root is None:
        return []
    if size and root + size > len(pe.data):
        raise ExeTextLabError("Resource directory 宣告範圍超出檔案。")
    results: list[dict[str, Any]] = []
    visited: set[int] = set()

    def walk(relative: int, path: list[str], depth: int) -> None:
        if depth > 4:
            raise ExeTextLabError("Resource directory 深度超出預期。")
        if relative in visited:
            return
        visited.add(relative)
        directory = root + relative
        if directory < root or directory + 16 > len(pe.data):
            raise ExeTextLabError("Resource directory 超出檔案範圍。")
        total = _u16(pe.data, directory + 12) + _u16(pe.data, directory + 14)
        if total > 8192 or directory + 16 + total * 8 > len(pe.data):
            raise ExeTextLabError("Resource entry 數量不合理。")
        for i in range(total):
            entry = directory + 16 + i * 8
            key = _resource_key(pe.data, root, entry)
            raw = _u32(pe.data, entry + 4)
            next_path = path + [key]
            if raw & 0x80000000:
                walk(raw & 0x7FFFFFFF, next_path, depth + 1)
                continue
            data_entry = root + (raw & 0x7FFFFFFF)
            if data_entry + 16 > len(pe.data):
                raise ExeTextLabError("Resource data entry 超出檔案範圍。")
            data_rva = _u32(pe.data, data_entry)
            data_size = _u32(pe.data, data_entry + 4)
            codepage = _u32(pe.data, data_entry + 8)
            file_offset = pe.rva_to_offset(data_rva)
            if file_offset is None or file_offset + data_size > len(pe.data):
                raise ExeTextLabError(f"Resource data 無法映射：RVA 0x{data_rva:X}")
            type_key = next_path[0]
            type_name = RESOURCE_TYPE_NAMES.get(int(type_key), f"TYPE_{type_key}") if type_key.isdigit() else type_key
            results.append({
                "type": type_key,
                "type_name": type_name,
                "name": next_path[1] if len(next_path) > 1 else "",
                "language": next_path[2] if len(next_path) > 2 else "",
                "rva": f"0x{data_rva:X}",
                "file_offset": file_offset,
                "size": data_size,
                "codepage": codepage,
                "path": next_path,
            })
    walk(0, [], 0)
    return results


def _read_var_string(data: bytes, pos: int, limit: int) -> tuple[str, int]:
    if pos + 2 > limit:
        raise ExeTextLabError("Dialog variable string 超出資源範圍。")
    first = _u16(data, pos)
    if first == 0:
        return "", pos + 2
    if first == 0xFFFF:
        if pos + 4 > limit:
            raise ExeTextLabError("Dialog ordinal 超出資源範圍。")
        return f"#{_u16(data, pos + 2)}", pos + 4
    chars: list[int] = []
    p = pos
    while p + 2 <= limit:
        c = _u16(data, p)
        p += 2
        if c == 0:
            return bytes().join(struct.pack("<H", x) for x in chars).decode("utf-16le", errors="replace"), p
        chars.append(c)
        if len(chars) > 32768:
            break
    raise ExeTextLabError("Dialog UTF-16 字串缺少結尾 NUL。")


def parse_dialog_resource(blob: bytes, resource: dict[str, Any]) -> dict[str, Any]:
    base, limit = 0, len(blob)
    if limit < 18:
        raise ExeTextLabError("Dialog 資源太短。")
    extended = _u16(blob, 0) == 1 and _u16(blob, 2) == 0xFFFF
    p = 0
    if extended:
        p = 4
        help_id = _u32(blob, p); p += 4
        ex_style = _u32(blob, p); p += 4
        style = _u32(blob, p); p += 4
        count = _u16(blob, p); p += 2
        x, y, cx, cy = (_i16(blob, p + j * 2) for j in range(4)); p += 8
    else:
        style = _u32(blob, p); p += 4
        ex_style = _u32(blob, p); p += 4
        count = _u16(blob, p); p += 2
        x, y, cx, cy = (_i16(blob, p + j * 2) for j in range(4)); p += 8
        help_id = None
    if count > 4096:
        raise ExeTextLabError("Dialog control 數量不合理。")
    menu, p = _read_var_string(blob, p, limit)
    window_class, p = _read_var_string(blob, p, limit)
    title, p = _read_var_string(blob, p, limit)
    font: dict[str, Any] | None = None
    if style & 0x40:  # DS_SETFONT
        if extended:
            if p + 6 > limit:
                raise ExeTextLabError("Extended Dialog font header 超出範圍。")
            point_size = _u16(blob, p); weight = _u16(blob, p + 2); italic = blob[p + 4]; charset = blob[p + 5]; p += 6
            face, p = _read_var_string(blob, p, limit)
            font = {"point_size": point_size, "weight": weight, "italic": italic, "charset": charset, "face": face}
        else:
            point_size = _u16(blob, p); p += 2
            face, p = _read_var_string(blob, p, limit)
            font = {"point_size": point_size, "face": face}
    controls: list[dict[str, Any]] = []
    for index in range(count):
        p = (p + 3) & ~3
        if extended:
            if p + 24 > limit:
                raise ExeTextLabError("Extended Dialog control header 超出範圍。")
            c_help = _u32(blob, p); c_ex = _u32(blob, p + 4); c_style = _u32(blob, p + 8)
            ix, iy, icx, icy = (_i16(blob, p + 12 + j * 2) for j in range(4))
            control_id = _u32(blob, p + 20); p += 24
        else:
            if p + 18 > limit:
                raise ExeTextLabError("Dialog control header 超出範圍。")
            c_style = _u32(blob, p); c_ex = _u32(blob, p + 4)
            ix, iy, icx, icy = (_i16(blob, p + 8 + j * 2) for j in range(4))
            control_id = _u16(blob, p + 16); p += 18
            c_help = None
        class_name, p = _read_var_string(blob, p, limit)
        text, p = _read_var_string(blob, p, limit)
        if p + 2 > limit:
            raise ExeTextLabError("Dialog control creation data 長度欄位超出範圍。")
        extra_size = _u16(blob, p); p += 2
        if p + extra_size > limit:
            raise ExeTextLabError("Dialog control creation data 超出範圍。")
        p += extra_size
        controls.append({
            "index": index, "id": control_id, "class": class_name, "text": text,
            "x": ix, "y": iy, "width": icx, "height": icy,
            "style": f"0x{c_style:X}", "extended_style": f"0x{c_ex:X}",
            "help_id": c_help,
        })
    return {
        "resource": resource,
        "template": "DLGTEMPLATEEX" if extended else "DLGTEMPLATE",
        "title": title, "menu": menu, "window_class": window_class,
        "x": x, "y": y, "width": cx, "height": cy,
        "style": f"0x{style:X}", "extended_style": f"0x{ex_style:X}",
        "help_id": help_id, "font": font, "controls": controls,
        "strings": [title, *(c["text"] for c in controls if c["text"] and not c["text"].startswith("#"))],
    }


def parse_string_table(blob: bytes, resource: dict[str, Any]) -> list[dict[str, Any]]:
    if len(blob) < 32:
        raise ExeTextLabError("StringTable 資源太短。")
    block_id = int(resource["name"]) if str(resource["name"]).isdigit() else 0
    rows: list[dict[str, Any]] = []
    p = 0
    for index in range(16):
        if p + 2 > len(blob):
            break
        length = _u16(blob, p); p += 2
        if length > 0x7FFF or p + length * 2 > len(blob):
            raise ExeTextLabError("StringTable 字串長度超出資源範圍。")
        text = blob[p:p + length * 2].decode("utf-16le", errors="replace")
        p += length * 2
        if text:
            rows.append({"string_id": (block_id - 1) * 16 + index, "text": text, "index": index})
    return rows


def extract_resource_texts(pe: PEImage, resources: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    dialogs: list[dict[str, Any]] = []
    strings: list[dict[str, Any]] = []
    for res in resources:
        blob = pe.data[res["file_offset"]:res["file_offset"] + res["size"]]
        if res["type"] == "5":
            try:
                dialogs.append(parse_dialog_resource(blob, res))
            except ExeTextLabError as exc:
                dialogs.append({"resource": res, "parse_error": str(exc), "strings": []})
        elif res["type"] == "6":
            try:
                strings.extend([{**x, "resource": res} for x in parse_string_table(blob, res)])
            except ExeTextLabError as exc:
                strings.append({"resource": res, "parse_error": str(exc)})
    return dialogs, strings


def _section_scan_ranges(pe: PEImage, include_code: bool) -> Iterable[tuple[Section, int, int]]:
    for sec in pe.sections:
        if not sec.raw_size:
            continue
        if sec.executable and not include_code:
            continue
        yield sec, sec.raw_offset, sec.raw_offset + sec.raw_size


def scan_utf16(data: bytes, section: str, start: int, end: int, endian: str = "little") -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    step = 2
    p = start + (start % 2)
    while p + 1 < end:
        run_start = p
        chars: list[int] = []
        while p + 1 < end:
            code = int.from_bytes(data[p:p + 2], endian)
            c = chr(code)
            if code == 0 or not (c.isprintable() or c in "\r\n\t"):
                break
            chars.append(code); p += 2
            if len(chars) > 8192:
                break
        if len(chars) >= 3:
            try:
                text = bytes().join(struct.pack("<H" if endian == "little" else ">H", c) for c in chars).decode("utf-16le" if endian == "little" else "utf-16be", errors="strict")
            except UnicodeDecodeError:
                text = ""
            terminated = p + 1 < end and data[p:p + 2] == b"\0\0"
            if _has_text_signal(text, "utf-16le" if endian == "little" else "utf-16be", data[run_start:run_start + len(chars) * 2], terminated):
                results.append({
                    "kind": "raw_string", "source": "UTF-16" + ("LE" if endian == "little" else "BE"),
                    "encoding": "utf-16le" if endian == "little" else "utf-16be",
                    "section": section, "file_offset": run_start, "byte_length": len(chars) * 2,
                    "terminator_hex": "00 00" if p + 1 < end and data[p:p + 2] == b"\0\0" else "",
                    "bytes_hex": data[run_start:run_start + len(chars) * 2].hex(" ").upper(),
                    "text": text,
                })
        if p == run_start:
            p += step
        elif p + 1 < end and data[p:p + 2] == b"\0\0":
            p += 2
    return results


def scan_ansi(data: bytes, section: str, start: int, end: int, encodings: Iterable[str]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    p = start
    while p < end:
        c = data[p]
        if not (0x20 <= c <= 0x7E or c >= 0x80 or c in (0x09, 0x0A, 0x0D)):
            p += 1
            continue
        run_start = p
        while p < end:
            c = data[p]
            if not (0x20 <= c <= 0x7E or c >= 0x80 or c in (0x09, 0x0A, 0x0D)):
                break
            p += 1
            if p - run_start > 8192:
                break
        raw = data[run_start:p]
        terminated = p < end and data[p] == 0
        if len(raw) >= 4:
            # ASCII is recorded once, separately from multibyte candidates.
            if all(0x20 <= x <= 0x7E or x in (9, 10, 13) for x in raw):
                try:
                    text = raw.decode("ascii", errors="strict")
                except UnicodeDecodeError:
                    text = ""
                if _has_text_signal(text, "ascii", raw, terminated):
                    results.append({
                        "kind": "raw_string", "source": "ANSI", "encoding": "ascii",
                        "section": section, "file_offset": run_start, "byte_length": len(raw),
                        "terminator_hex": "00" if terminated else "",
                        "bytes_hex": raw.hex(" ").upper(), "text": text,
                    })
            if any(x >= 0x80 for x in raw):
                for encoding in encodings:
                    try:
                        text = raw.decode(encoding, errors="strict")
                    except (UnicodeDecodeError, LookupError):
                        continue
                    if not _has_text_signal(text, encoding, raw, terminated):
                        continue
                    results.append({
                        "kind": "raw_string", "source": "ANSI", "encoding": encoding,
                        "section": section, "file_offset": run_start, "byte_length": len(raw),
                        "terminator_hex": "00" if terminated else "",
                        "bytes_hex": raw.hex(" ").upper(), "text": text,
                    })
        # Skip one-byte terminator and continue.
        if terminated:
            p += 1
    return results


def analyze_file(path: Path | str, encodings: Iterable[str] = DEFAULT_ENCODINGS, include_code: bool = False) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise ExeTextLabError(f"找不到 EXE：{source}")
    data = source.read_bytes()
    pe = PEImage(data)
    resources = enumerate_resources(pe)
    dialogs, string_table = extract_resource_texts(pe, resources)
    candidates: list[dict[str, Any]] = []
    for section, start, end in _section_scan_ranges(pe, include_code):
        candidates.extend(scan_ansi(data, section.name, start, end, encodings))
        candidates.extend(scan_utf16(data, section.name, start, end, "little"))
        candidates.extend(scan_utf16(data, section.name, start, end, "big"))
    candidates.sort(key=lambda x: (x["file_offset"], x["encoding"], x["text"]))
    return {
        "tool": APP_NAME,
        "tool_version": APP_VERSION,
        "file": str(source),
        "file_size": len(data),
        "sha256": sha256_bytes(data),
        "git_blob_sha1": git_blob_sha1(data),
        "pe": pe.info(),
        "resource_count": len(resources),
        "resources": resources,
        "dialogs": dialogs,
        "string_table": string_table,
        "scan_options": {"encodings": list(encodings), "include_code_section": include_code},
        "candidate_count": len(candidates),
        "candidates": candidates,
        "notice": "ANSI 多位元組候選解碼不等於自動判定正確編碼；需結合字串參照、API 呼叫及遊戲實際結果確認。",
    }


def save_report(report: dict[str, Any], output: Path | str) -> Path:
    target = Path(output).expanduser().resolve()
    if target.exists():
        raise ExeTextLabError(f"報告檔已存在，拒絕覆蓋：{target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)
        stream.write("\n")
    return target


def _parse_offset(value: Any) -> int:
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        result = int(value.strip(), 0)
    else:
        raise ExeTextLabError(f"offset 格式錯誤：{value!r}")
    if result < 0:
        raise ExeTextLabError("offset 不可為負數。")
    return result


def _hex_bytes(value: str, label: str) -> bytes:
    try:
        return bytes.fromhex(value)
    except (TypeError, ValueError) as exc:
        raise ExeTextLabError(f"{label} 不是有效的十六進位位元組。") from exc


def load_patch_profile(path: Path | str) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    try:
        profile = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExeTextLabError(f"無法讀取修補設定：{exc}") from exc
    if not isinstance(profile, dict) or profile.get("format") != "exetextlab-patch-profile":
        raise ExeTextLabError("不是 ExeTextLab 修補設定檔。")
    if profile.get("profile_version") != 1:
        raise ExeTextLabError("不支援的修補設定版本。")
    if not isinstance(profile.get("patches"), list) or not profile["patches"]:
        raise ExeTextLabError("修補設定沒有 patches 項目。")
    return profile


def build_patch_profile(
    input_path: Path | str,
    patches: list[dict[str, Any]],
    profile_name: str = "自訂修補設定",
    include_sha256: bool = True,
) -> dict[str, Any]:
    source = Path(input_path).expanduser().resolve()
    data = source.read_bytes()
    normalized: list[dict[str, Any]] = []
    for item in patches:
        offset = _parse_offset(item["offset"])
        original = _hex_bytes(item["original_hex"], "original_hex")
        if not original:
            raise ExeTextLabError("original_hex 不可為空。")
        entry: dict[str, Any] = {
            "offset": f"0x{offset:X}",
            "original_hex": original.hex(" ").upper(),
            "description": str(item.get("description", "")),
        }
        if "replacement_text" in item:
            encoding = str(item.get("encoding", "gbk"))
            terminator = _hex_bytes(str(item.get("terminator_hex", "00")), "terminator_hex")
            padding = _hex_bytes(str(item.get("padding_hex", "00")), "padding_hex")
            if len(padding) != 1:
                raise ExeTextLabError("padding_hex 必須恰好是一個位元組。")
            try:
                replacement = str(item["replacement_text"]).encode(encoding, errors="strict") + terminator
            except (UnicodeEncodeError, LookupError) as exc:
                raise ExeTextLabError(f"替換文字無法使用 {encoding} 編碼：{exc}") from exc
            if len(replacement) > len(original):
                raise ExeTextLabError(f"替換文字超過原字串空間：0x{offset:X}（{len(replacement)} > {len(original)}）")
            replacement += padding * (len(original) - len(replacement))
            entry.update({"replacement_text": str(item["replacement_text"]), "encoding": encoding,
                          "terminator_hex": terminator.hex(" ").upper(), "padding_hex": padding.hex(" ").upper()})
        elif "replacement_hex" in item:
            replacement = _hex_bytes(str(item["replacement_hex"]), "replacement_hex")
            if len(replacement) != len(original):
                raise ExeTextLabError("replacement_hex 必須與 original_hex 等長；不支援隱式擴張或縮短。")
            entry["replacement_hex"] = replacement.hex(" ").upper()
        else:
            raise ExeTextLabError("每個 patch 必須包含 replacement_text 或 replacement_hex。")
        if offset + len(original) > len(data):
            raise ExeTextLabError(f"修補範圍超出輸入檔：0x{offset:X}")
        if data[offset:offset + len(original)] != original:
            raise ExeTextLabError(f"原始位元組不符：0x{offset:X}；實際={data[offset:offset + len(original)].hex(' ').upper()}；預期={original.hex(' ').upper()}")
        normalized.append(entry)
    normalized.sort(key=lambda x: _parse_offset(x["offset"]))
    for left, right in zip(normalized, normalized[1:]):
        lo = _parse_offset(left["offset"]); hi = _parse_offset(right["offset"])
        if lo + len(_hex_bytes(left["original_hex"], "original_hex")) > hi:
            raise ExeTextLabError(f"修補區間重疊：{left['offset']} 與 {right['offset']}")
    target: dict[str, Any] = {"file_size": len(data)}
    if include_sha256:
        target["sha256"] = sha256_bytes(data)
    return {"format": "exetextlab-patch-profile", "profile_version": 1,
            "profile_name": profile_name, "target": target, "patches": normalized}


def apply_patch_profile(source_path: Path | str, profile: dict[str, Any], output_path: Path | str) -> Path:
    source = Path(source_path).expanduser().resolve()
    output = Path(output_path).expanduser().resolve()
    if source == output:
        raise ExeTextLabError("輸出路徑不可與來源 EXE 相同。")
    if not source.is_file():
        raise ExeTextLabError(f"找不到輸入 EXE：{source}")
    if output.exists():
        raise ExeTextLabError(f"輸出檔已存在，拒絕覆蓋：{output}")
    data = source.read_bytes()
    target = profile.get("target", {})
    if "file_size" in target and int(target["file_size"]) != len(data):
        raise ExeTextLabError("輸入檔大小與修補設定不符。")
    if "sha256" in target and str(target["sha256"]).lower() != sha256_bytes(data):
        raise ExeTextLabError("輸入檔 SHA-256 與修補設定不符。")
    patches = profile.get("patches")
    if not isinstance(patches, list) or not patches:
        raise ExeTextLabError("修補設定沒有 patches 項目。")
    prepared: list[tuple[int, bytes, bytes, str]] = []
    for item in patches:
        offset = _parse_offset(item["offset"])
        original = _hex_bytes(item["original_hex"], "original_hex")
        if "replacement_hex" in item:
            replacement = _hex_bytes(str(item["replacement_hex"]), "replacement_hex")
        else:
            encoding = str(item.get("encoding", "gbk"))
            terminator = _hex_bytes(str(item.get("terminator_hex", "00")), "terminator_hex")
            padding = _hex_bytes(str(item.get("padding_hex", "00")), "padding_hex")
            if len(padding) != 1:
                raise ExeTextLabError("padding_hex 必須恰好是一個位元組。")
            try:
                replacement = str(item["replacement_text"]).encode(encoding, errors="strict") + terminator
            except (UnicodeEncodeError, LookupError) as exc:
                raise ExeTextLabError(f"替換文字無法使用 {encoding} 編碼：{exc}") from exc
            if len(replacement) > len(original):
                raise ExeTextLabError(f"替換文字超過原字串空間：0x{offset:X}")
            replacement += padding * (len(original) - len(replacement))
        if len(original) != len(replacement):
            raise ExeTextLabError("每個 patch 的替換位元組數必須與原始區間等長。")
        if offset + len(original) > len(data):
            raise ExeTextLabError(f"修補範圍超出輸入檔：0x{offset:X}")
        if data[offset:offset + len(original)] != original:
            raise ExeTextLabError(f"原始位元組不符：0x{offset:X}，已中止全部修改。")
        prepared.append((offset, original, replacement, str(item.get("description", ""))))
    prepared.sort(key=lambda x: x[0])
    for a, b in zip(prepared, prepared[1:]):
        if a[0] + len(a[1]) > b[0]:
            raise ExeTextLabError("修補區間重疊，已中止全部修改。")
    result = bytearray(data)
    for offset, original, replacement, _desc in prepared:
        result[offset:offset + len(original)] = replacement
    # Final in-memory checks before writing.
    for offset, _original, replacement, _desc in prepared:
        if result[offset:offset + len(replacement)] != replacement:
            raise ExeTextLabError("內部驗證失敗，未輸出檔案。")
    output.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    fd = os.open(output, flags, 0o666)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(result)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        try:
            output.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return output


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        fn = getattr(stream, "reconfigure", None)
        if callable(fn):
            try:
                fn(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="PE 執行檔字串／資源分析與安全位元組修補工具")
    sub = parser.add_subparsers(dest="command", required=True)
    analyze = sub.add_parser("analyze", help="分析 EXE 並輸出 JSON 報告")
    analyze.add_argument("input", type=Path)
    analyze.add_argument("--out", type=Path, default=None)
    analyze.add_argument("--encodings", default=",".join(DEFAULT_ENCODINGS))
    analyze.add_argument("--include-code", action="store_true", help="連 .text 等可執行 Section 也掃描（結果會增加誤判）")
    patch = sub.add_parser("patch", help="依 JSON 修補設定安全修改並另存新檔")
    patch.add_argument("input", type=Path)
    patch.add_argument("profile", type=Path)
    patch.add_argument("output", type=Path)
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    _configure_console()
    args = _parser().parse_args(argv)
    try:
        if args.command == "analyze":
            encodings = tuple(x.strip() for x in args.encodings.split(",") if x.strip())
            report = analyze_file(args.input, encodings=encodings, include_code=args.include_code)
            output = args.out or args.input.with_name(args.input.stem + "_ExeTextLab_Report.json")
            save_report(report, output)
            print(f"[OK] 已完成分析：{output}")
            print(f"[INFO] PE={report['pe']['format']}；資源={report['resource_count']}；文字候選={report['candidate_count']}")
            print(f"[INFO] SHA-256：{report['sha256']}")
        elif args.command == "patch":
            profile = load_patch_profile(args.profile)
            output = apply_patch_profile(args.input, profile, args.output)
            print(f"[OK] 已輸出修補檔：{output}")
        return 0
    except (ExeTextLabError, OSError, KeyError, ValueError, TypeError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
