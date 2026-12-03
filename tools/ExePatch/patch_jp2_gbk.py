#!/usr/bin/env python3
"""Patch the verified JP2.exe build for the GBK conversion."""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
from pathlib import Path
from typing import Iterable

TOOL_VERSION = "1.1.0"

EXPECTED_SIZE = 1_003_520
EXPECTED_GIT_BLOB_SHA1 = "85971f6c3ef93a86b1550830056ded02e38d3736"

PE_OFFSET = 0x128
EXPECTED_MACHINE = 0x014C
EXPECTED_SECTION_COUNT = 4
EXPECTED_TIMESTAMP = 0x55F2C992
EXPECTED_OPTIONAL_MAGIC = 0x010B
EXPECTED_ENTRY_POINT = 0x000A8DCF
EXPECTED_IMAGE_BASE = 0x00400000

# 保留原始字碼頁解析函式。
# 不可改成固定 mov eax, 936，否則可能影響自訂人名等處理路徑。
RESOLVER_CALL_OFFSET = 0xADCDE
EXPECTED_RESOLVER_CALL = bytes.fromhex("E8 95 01 00 00")
BROKEN_HARDCODED_CP936 = bytes.fromhex("B8 A8 03 00 00")

# 這五個動態文字標記在原始 JP2.exe 中以 CP932 bytes 儲存。
# EXE 的文字替換函式會直接比對 bytes，不會先轉成 Unicode；
# 因此 GBK 劇本中的同一標記必須使用對應的 GBK bytes。
# (file offset, original bytes, replacement bytes, description)
NAME_TOKEN_PATCHES = (
    (0xD18B0, bytes.fromhex("81 90 83 C3"), bytes.fromhex("A1 E7 A6 C5"), "動態文字標記：＄ε（CP932 → GBK）"),
    (0xD18B8, bytes.fromhex("81 90 83 C2"), bytes.fromhex("A1 E7 A6 C4"), "動態文字標記：＄δ（CP932 → GBK）"),
    (0xD18C0, bytes.fromhex("81 90 83 C1"), bytes.fromhex("A1 E7 A6 C3"), "動態文字標記：＄γ（CP932 → GBK）"),
    (0xD18C8, bytes.fromhex("81 90 83 C0"), bytes.fromhex("A1 E7 A6 C2"), "自訂人名標記：＄β（CP932 → GBK）"),
    (0xD18D0, bytes.fromhex("81 90 83 BF"), bytes.fromhex("A1 E7 A6 C1"), "動態文字標記：＄α（CP932 → GBK）"),
)

PATCHES = (
    (0x0DE23, bytes.fromhex("80"), bytes.fromhex("86"), "GDI 字型字元集：日文 → GB2312"),
    (0xD17D0, bytes.fromhex("81 40"), bytes.fromhex("A1 A1"), "全形空白對應"),
    (0xD1824, bytes.fromhex("81 75"), bytes.fromhex("A1 B8"), "左引號對應"),
    (0xD182C, bytes.fromhex("81 76"), bytes.fromhex("A1 B9"), "右引號對應"),
    *NAME_TOKEN_PATCHES,
)


class PatchError(Exception):
    """Raised when the input EXE is not the expected, unmodified JP2 build."""


def _configure_console_encoding() -> None:
    """
    統一 stdout / stderr 為 UTF-8。

    GitHub Windows Runner 的預設輸出編碼可能是 cp1252，
    無法輸出繁體中文，導致 EXE 修改完成後才發生 UnicodeEncodeError。
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def git_blob_sha1(data: bytes) -> str:
    """Return Git's SHA-1 for a blob (not the plain-file SHA-1)."""
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def _validate_pe(data: bytes) -> None:
    if len(data) < PE_OFFSET + 24 + 32:
        raise PatchError("檔案長度不足，無法讀取 PE 標頭。")

    if _u32(data, 0x3C) != PE_OFFSET:
        raise PatchError("PE 標頭位置不符，這不是支援的 JP2.exe 版本。")

    if data[PE_OFFSET:PE_OFFSET + 4] != b"PE\0\0":
        raise PatchError("找不到有效的 PE\\0\\0 標記。")

    coff = PE_OFFSET + 4
    machine = _u16(data, coff)
    sections = _u16(data, coff + 2)
    timestamp = _u32(data, coff + 4)

    optional = coff + 20
    optional_magic = _u16(data, optional)
    entry_point = _u32(data, optional + 16)
    image_base = _u32(data, optional + 28)

    actual = (
        machine,
        sections,
        timestamp,
        optional_magic,
        entry_point,
        image_base,
    )

    expected = (
        EXPECTED_MACHINE,
        EXPECTED_SECTION_COUNT,
        EXPECTED_TIMESTAMP,
        EXPECTED_OPTIONAL_MAGIC,
        EXPECTED_ENTRY_POINT,
        EXPECTED_IMAGE_BASE,
    )

    labels = (
        "CPU 架構",
        "Section 數量",
        "PE 時間戳記",
        "Optional Header 類型",
        "Entry Point",
        "ImageBase",
    )

    for label, got, want in zip(labels, actual, expected):
        if got != want:
            raise PatchError(
                f"{label}不符：讀到 0x{got:X}，預期 0x{want:X}。"
            )


def _check_patch_sites(data: bytes) -> None:
    current = [
        data[offset:offset + len(old)]
        for offset, old, new, _description in PATCHES
    ]

    originals = [old for _, old, _, _ in PATCHES]
    replacements = [new for _, _, new, _ in PATCHES]

    if current == replacements:
        raise PatchError(
            "這個 JP2.exe 看起來已經套用過 GBK 修改，拒絕重複處理。"
        )

    if current != originals:
        for (offset, old, new, description), found in zip(PATCHES, current):
            if found != old:
                raise PatchError(
                    f"修改位置 0x{offset:X} 的原始位元組不符"
                    f"（{description}）。\n"
                    f"讀到：{found.hex(' ').upper()}；"
                    f"預期：{old.hex(' ').upper()}。"
                )


def patch_bytes(
    data: bytes,
    *,
    require_exact_source: bool = True,
) -> bytes:
    """
    Return patched bytes.

    By default, accept only the exact repository JP2.exe.
    """
    if len(data) != EXPECTED_SIZE:
        raise PatchError(
            f"檔案大小不符：{len(data):,} bytes；"
            f"預期 {EXPECTED_SIZE:,} bytes。"
        )

    _validate_pe(data)

    resolver = data[
        RESOLVER_CALL_OFFSET:
        RESOLVER_CALL_OFFSET + len(EXPECTED_RESOLVER_CALL)
    ]

    if resolver == BROKEN_HARDCODED_CP936:
        raise PatchError(
            "偵測到已知錯誤版本：原本的字碼頁選擇函式已被改成固定 CP936。\n"
            "此版本可能影響自訂人名等輸入路徑，不支援繼續修改。"
        )

    if resolver != EXPECTED_RESOLVER_CALL:
        raise PatchError(
            "JP2.exe 的字碼頁解析函式呼叫不符，"
            "為避免破壞自訂人名及其他編碼路徑，已停止修改。"
        )

    _check_patch_sites(data)

    if require_exact_source:
        actual_hash = git_blob_sha1(data)

        if actual_hash.lower() != EXPECTED_GIT_BLOB_SHA1:
            raise PatchError(
                "檔案雖然通過部分 PE／位元組檢查，"
                "但 Git blob SHA-1 不符。\n"
                f"讀到：{actual_hash}\n"
                f"預期：{EXPECTED_GIT_BLOB_SHA1}\n"
                "請使用專案 test/JP2.exe 的原始檔，"
                "不要使用其他日版或已修改版本。"
            )

    result = bytearray(data)

    for offset, _old, new, _description in PATCHES:
        result[offset:offset + len(new)] = new

    # 確認字碼頁解析函式呼叫保持原樣。
    if (
        result[
            RESOLVER_CALL_OFFSET:
            RESOLVER_CALL_OFFSET + len(EXPECTED_RESOLVER_CALL)
        ]
        != EXPECTED_RESOLVER_CALL
    ):
        raise PatchError(
            "內部驗證失敗：字碼頁解析函式呼叫遭到改動。"
        )

    return bytes(result)


def patch_file(
    source_path: Path | str,
    output_path: Path | str,
) -> Path:
    """Patch source_path into a new output file; never overwrite an existing file."""
    source = Path(source_path).expanduser().resolve()
    output = Path(output_path).expanduser().resolve()

    if source == output:
        raise PatchError(
            "輸出路徑不能與來源 EXE 相同，原始檔不會被覆蓋。"
        )

    if not source.is_file():
        raise PatchError(f"找不到來源檔案：{source}")

    if output.exists():
        raise PatchError(
            f"輸出檔已存在，為避免覆蓋而停止：{output}"
        )

    if not output.parent.is_dir():
        raise PatchError(
            f"輸出資料夾不存在：{output.parent}"
        )

    original = source.read_bytes()
    patched = patch_bytes(original, require_exact_source=True)

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL

    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY

    fd = None

    try:
        fd = os.open(output, flags, 0o666)

        with os.fdopen(fd, "wb") as stream:
            fd = None
            stream.write(patched)
            stream.flush()
            os.fsync(stream.fileno())

    except FileExistsError as exc:
        raise PatchError(
            f"輸出檔已存在，沒有覆蓋：{output}"
        ) from exc

    except OSError as exc:
        try:
            output.unlink(missing_ok=True)
        except OSError:
            pass

        raise PatchError(
            f"寫入輸出檔失敗：{exc}"
        ) from exc

    finally:
        if fd is not None:
            os.close(fd)

    return output


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="將指定版本的日版 JP2.exe 套用 GBK 位元組及動態文字標記修正。"
    )

    parser.add_argument(
        "source",
        type=Path,
        help="專案 test/JP2.exe 原始檔",
    )

    parser.add_argument(
        "output",
        type=Path,
        help="新輸出檔，例如 JP2_GBK.exe（不得已存在）",
    )

    return parser


def main(argv: Iterable[str] | None = None) -> int:
    # 必須在 argparse 與錯誤輸出前設定，避免中文訊息造成編碼例外。
    _configure_console_encoding()

    args = _build_parser().parse_args(argv)

    try:
        output = patch_file(args.source, args.output)

    except (PatchError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    print(f"[OK] 已輸出：{output}")
    print("[INFO] 已轉換五個動態文字標記（＄α～＄ε），包含自訂人名標記＄β。")
    print("[INFO] 原始 JP2.exe 未修改；字碼頁解析函式呼叫保持不變。")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
