#!/usr/bin/env python3
"""Patch the verified JP2.exe build for GBK text and Traditional Chinese dialogs."""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
from pathlib import Path
from typing import Iterable

TOOL_VERSION = "1.4.0"

EXPECTED_SIZE = 1_003_520
EXPECTED_GIT_BLOB_SHA1 = "85971f6c3ef93a86b1550830056ded02e38d3736"

PE_OFFSET = 0x128
EXPECTED_MACHINE = 0x014C
EXPECTED_SECTION_COUNT = 4
EXPECTED_TIMESTAMP = 0x55F2C992
EXPECTED_OPTIONAL_MAGIC = 0x010B
EXPECTED_ENTRY_POINT = 0x000A8DCF
EXPECTED_IMAGE_BASE = 0x00400000

# 保留原始字碼頁解析函式，不可改成固定 mov eax, 936。
RESOLVER_CALL_OFFSET = 0xADCDE
EXPECTED_RESOLVER_CALL = bytes.fromhex("E8 95 01 00 00")
BROKEN_HARDCODED_CP936 = bytes.fromhex("B8 A8 03 00 00")

# (file offset, original bytes, replacement bytes, description)
NAME_TOKEN_PATCHES = (
    (0xD18B0, bytes.fromhex("81 90 83 C3"), bytes.fromhex("A1 E7 A6 C5"), "動態文字標記：＄ε（CP932 → GBK）"),
    (0xD18B8, bytes.fromhex("81 90 83 C2"), bytes.fromhex("A1 E7 A6 C4"), "動態文字標記：＄δ（CP932 → GBK）"),
    (0xD18C0, bytes.fromhex("81 90 83 C1"), bytes.fromhex("A1 E7 A6 C3"), "動態文字標記：＄γ（CP932 → GBK）"),
    (0xD18C8, bytes.fromhex("81 90 83 C0"), bytes.fromhex("A1 E7 A6 C2"), "自訂人名標記：＄β（CP932 → GBK）"),
    (0xD18D0, bytes.fromhex("81 90 83 BF"), bytes.fromhex("A1 E7 A6 C1"), "動態文字標記：＄α（CP932 → GBK）"),
)

BYTE_PATCHES = (
    (0x0DE23, bytes.fromhex("80"), bytes.fromhex("86"), "GDI 字型字元集：日文 → GB2312"),
    (0xD17D0, bytes.fromhex("81 40"), bytes.fromhex("A1 A1"), "全形空白對應"),
    (0xD1824, bytes.fromhex("81 75"), bytes.fromhex("A1 B8"), "左引號對應"),
    (0xD182C, bytes.fromhex("81 76"), bytes.fromhex("A1 B9"), "右引號對應"),
    *NAME_TOKEN_PATCHES,
)

# 僅修改顯示／畫面設定相關 Dialog。資源內字串維持 UTF-16 LE。
DIALOG_IDS_TO_TRANSLATE = (116, 118, 119, 120, 121, 122, 124, 125, 126, 127, 128, 129, 130, 131, 135)
DIALOG_LANGUAGE_ID = 1041  # Japanese resource language; template strings themselves are UTF-16 LE.

# 以完整原文比對，避免誤改遊戲劇本或其他資源。
# 啟動設定精靈有三段動態提示不在 Dialog 資源中，而是放在 .data 的 CP932 C 字串。
# 它們由 CreateDialogParamA 建立的 ANSI 對話框流程在執行時取用，
# 因此必須改成 CP936/GBK 位元組；只翻譯 UTF-16 LE Dialog 資源不會碰到這些字串。
# 格式：(file offset, 原始日文, 台灣正體中文, 說明)。
DYNAMIC_PROMPT_TEXTS = (
    (
        0xD3F70,
        "画面上にキャラクターと背景が正常に表示されていますか？　表示されていたら『はい』ボタンを、表示されていなければ『いいえ』ボタンをクリックしてください。",
        "畫面上的角色與背景是否都能正常顯示？若能正常顯示，請按「是」；若無法正常顯示，請按「否」。",
        "顯示設定：角色與背景顯示確認",
    ),
    (
        0xD4018,
        "ディスプレイ設定はこれで終了です。　この設定でよろしいですか？\n※『いいえ』の場合は再設定を行います。",
        "顯示設定已完成。要使用目前的設定嗎？\n※選擇「否」將重新進行設定。",
        "顯示設定：完成確認",
    ),
    (
        0xD4088,
        "画面を設定選択画面に戻ります。",
        "返回畫面設定選擇頁面。",
        "顯示設定：返回選擇頁面提示",
    ),
    (
        0xD40B0,
        "画面クオリティの設定を行います。\n画面のクオリティ設定時に、一時的にフル画面モードになり、画面がちらつくことがありますので、ご注意ください。",
        "接下來將設定畫面品質。\n設定時畫面可能會暫時切換為全螢幕並閃爍，請留意。",
        "顯示設定：畫面品質說明",
    ),
    (
        0xD4160,
        "次回起動設定を選択してください。",
        "請選擇下次啟動時的設定。",
        "顯示設定：下次啟動選項",
    ),
    (
        0xD418C,
        "次回起動時にも画面表示設定ダイアログを表示しますか？\n現在正常に表示されている場合は必要ありません。\n※コンフィグ画面で再表示する設定が可能です",
        "下次啟動時也要顯示畫面設定視窗嗎？\n如果目前畫面顯示正常，就不需要再次設定。\n※也可以在設定畫面中重新開啟此視窗。",
        "顯示設定：下次是否顯示設定視窗",
    ),
    (
        0xD421C,
        "フルスクリーン処理設定を選択してください。\u3000\u3000\u3000\u3000タイプ１：ディスプレイの解像度を変更ます。\u3000\u3000\u3000\u3000タイプ２：画像を画面サイズに拡大します。",
        "請選擇全螢幕處理方式。\n類型 1：變更顯示器解析度。\n類型 2：將圖片放大至畫面尺寸。",
        "顯示設定：全螢幕處理方式說明",
    ),
    (
        0xD42BC,
        "画面の左上にサムネイル画像が正常に表示されていますか？",
        "畫面左上角的縮圖是否正常顯示？",
        "顯示設定：縮圖顯示確認",
    ),
    (
        0xD4308,
        "サムネイル取得テスト。",
        "縮圖取得測試。",
        "顯示設定：縮圖測試標題",
    ),
    (
        0xD4328,
        "システム画面は正常に表示されていますか？",
        "系統畫面是否正常顯示？",
        "顯示設定：系統畫面顯示確認",
    ),
    (
        0xD4354,
        "システム画面表示テスト。",
        "系統畫面顯示測試。",
        "顯示設定：系統畫面測試標題",
    ),
    (
        0xD4378,
        "画面上に背景とロゴが正常に表示されていますか？",
        "畫面上的背景與標誌是否正常顯示？",
        "顯示設定：背景與標誌顯示確認",
    ),
    (
        0xD43B0,
        "解像度を選択後『解像度の切り替え』ボタンをクリックし、解像度を設定してください。解像度を設定したら、『次へ』ボタンをクリックしてください。",
        "選擇解析度後，按下「套用解析度」按鈕即可設定。\n設定完成後，請按「下一步」。",
        "顯示設定：解析度操作說明",
    ),
    (
        0xD443C,
        "これから、画像処理のテストを行います。\n画面上に、背景・ロゴ・テキストウィンドウ・テキストが表示されます。\nこれから行う設定できれいに表示されるものを選択してください。",
        "接下來將進行圖片處理測試。\n畫面上會顯示背景、標誌、文字視窗及文字。\n請選擇能讓這些內容顯示最清晰的設定。",
        "顯示設定：圖片處理測試說明",
    ),
    (
        0xD44F4,
        "ディスプレイ設定を行いますか？\n\n※『はい』を選択されますと、描画設定は初期化されますのでご注意ください。",
        "要進行顯示設定嗎？\n\n※請注意：選擇「是」後，繪圖設定將會恢復預設值。",
        "顯示設定：顯示設定確認提示",
    ),
    (
        0xD4570,
        "タイプ３（標準）",
        "類型 3（標準）",
        "顯示設定：類型 3 標準選項",
    ),
    (
        0xD4584,
        "タイプ１",
        "類型 1",
        "顯示設定：類型 1 選項",
    ),
    (
        0xD4590,
        "タイプ３",
        "類型 3",
        "顯示設定：類型 3 選項",
    ),
    (
        0xD459C,
        "タイプ２",
        "類型 2",
        "顯示設定：類型 2 選項",
    ),
    (
        0xD45A8,
        "タイプ１（標準）",
        "類型 1（標準）",
        "顯示設定：類型 1 標準選項",
    ),
    (
        0xD45BC,
        "タイプ９",
        "類型 9",
        "顯示設定：類型 9 選項",
    ),
    (
        0xD45C8,
        "タイプ８",
        "類型 8",
        "顯示設定：類型 8 選項",
    ),
    (
        0xD45D4,
        "タイプ７",
        "類型 7",
        "顯示設定：類型 7 選項",
    ),
    (
        0xD45E0,
        "タイプ６",
        "類型 6",
        "顯示設定：類型 6 選項",
    ),
    (
        0xD45EC,
        "タイプ５",
        "類型 5",
        "顯示設定：類型 5 選項",
    ),
    (
        0xD45F8,
        "タイプ４",
        "類型 4",
        "顯示設定：類型 4 選項",
    ),
    (
        0xD4604,
        "タイプ１０",
        "類型 10",
        "顯示設定：類型 10 選項",
    ),
)


def _build_dynamic_prompt_patches() -> tuple[tuple[int, bytes, bytes, str], ...]:
    patches = []
    for offset, original_text, translated_text, description in DYNAMIC_PROMPT_TEXTS:
        original = original_text.encode("cp932", errors="strict")
        translated = translated_text.encode("gbk", errors="strict")
        if len(translated) > len(original):
            raise RuntimeError(
                f"{description} 的 GBK 翻譯長度 {len(translated)} 超過原始字串容量 {len(original)}。"
            )
        # 原始區域長度固定；以 NUL 填滿縮短後的空間，維持 C 字串終止及後續位址不變。
        replacement = translated + (b"\0" * (len(original) - len(translated)))
        patches.append((offset, original, replacement, description))
    return tuple(patches)


DYNAMIC_PROMPT_PATCHES = _build_dynamic_prompt_patches()


DIALOG_TRANSLATIONS = {
    "描画設定": "顯示設定",
    "ウィンドウ解像度設定": "視窗解析度設定",
    "画像の描画処理設定": "圖片繪製處理設定",
    "サムネイルの取得設定": "縮圖取得設定",
    "ウィンドウの拡縮処理設定": "視窗縮放處理設定",
    "フルスクリーンの処理設定": "全螢幕處理設定",
    "設定完了の確認": "設定完成確認",
    "画像の取得処理設定": "圖片取得處理設定",
    "フルスクリーンタイプ設定": "全螢幕顯示類型設定",
    "設定": "設定",
    "ｷｬﾝｾﾙ": "取消",
    "次へ": "下一步",
    "戻る": "上一步",
    "決定": "確定",
    "完了": "完成",
    "描画設定": "顯示設定",
    "画像の描画タイプ": "圖片繪製方式",
    "画像の取得タイプ": "圖片載入方式",
    "サムネイルの取得タイプ": "縮圖載入方式",
    "ウィンドウモード時のウィンドウの拡縮の処理タイプ": "視窗模式縮放方式",
    "フルスクリーンモード時のウィンドウの拡縮の処理タイプ": "全螢幕模式縮放方式",
    "ウィンドウの拡縮の処理タイプ": "視窗縮放方式",
    "フルスクリーンの処理タイプ": "全螢幕處理方式",
    "ウィンドウ解像度": "視窗解析度",
    "次回起動時もダイアログを表示する": "下次啟動時仍顯示此設定視窗",
    "画像切り替えエフェクトを使用する": "使用圖片切換特效",
    "解像度の切り替え": "套用解析度",
    "ウィンドウの解像度を選択してください。\n※解像度を変更した後に、\n「解像度切り替え」ボタンを押して、\nウィンドウ解像度を変更してください。": (
        "請選擇視窗解析度。\n※變更後，按「套用解析度」\n即可套用新的視窗解析度。"
    ),
    "画像を描画する処理タイプの設定を行ってください。": "請選擇圖片繪製的處理方式。",
    "サムネイルを作成する際の処理タイプの設定を行ってください。": "請選擇建立縮圖時使用的處理方式。",
    "ウィンドウを拡縮する際の処理タイプの設定を行ってください。\n※Windows Vista/7 は、タイプ２ を選択しないと画像が、\n   ぎざぎざに表示されることがあります": (
        "請選擇視窗縮放時使用的處理方式。\n※Windows Vista／7 若未選擇「類型 2」，\n圖片可能會出現鋸齒。"
    ),
    "フルスクリーン化をする時の処理タイプの設定を行ってください。": "請選擇全螢幕顯示的處理方式。",
    "次回起動時にも画面表示設定ダイアログを表示する。": "下次啟動時仍顯示畫面設定視窗。",
    "設定された内容で、ゲームを起動しますが、よろしいでしょうか？": "將依照目前設定啟動遊戲，確定嗎？",
    "画像の取得タイプの設定を行ってください。": "請設定圖片載入方式。",
    "表示描画タイプ決定": "確定顯示方式",
    "画像描画の方法が４タイプあります。\n一番適切な表示タイプを選択して下さい。": "圖片繪製方式共有 4 種。\n請選擇最適合的顯示方式。",
    "サンプル画面表示": "顯示範例畫面",
    "Static": "提示",
    "はい": "是",
    "いいえ": "否",
    "現在選択されているフォント": "目前選取的字型",
    "選択できるフォントリスト": "可選擇的字型清單",
    "フォントの大きさ": "字型大小",
}


# 相容既有測試與文件命名。
PATCHES = BYTE_PATCHES


class PatchError(Exception):
    """Raised when the input EXE is not the expected, unmodified JP2 build."""


def _configure_console_encoding() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def git_blob_sha1(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def _u16(data: bytes | bytearray, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def _u32(data: bytes | bytearray, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def _i16(data: bytes | bytearray, offset: int) -> int:
    return struct.unpack_from("<h", data, offset)[0]


def _p16(value: int) -> bytes:
    return struct.pack("<H", value)


def _p32(value: int) -> bytes:
    return struct.pack("<I", value)


def _align(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def _validate_pe(data: bytes) -> None:
    if len(data) < PE_OFFSET + 24 + 32:
        raise PatchError("檔案長度不足，無法讀取 PE 標頭。")
    if _u32(data, 0x3C) != PE_OFFSET:
        raise PatchError("PE 標頭位置不符，這不是支援的 JP2.exe 版本。")
    if data[PE_OFFSET:PE_OFFSET + 4] != b"PE\0\0":
        raise PatchError("找不到有效的 PE\\0\\0 標記。")

    coff = PE_OFFSET + 4
    machine = _u16(data, coff)
    section_count = _u16(data, coff + 2)
    timestamp = _u32(data, coff + 4)
    optional = coff + 20
    optional_magic = _u16(data, optional)
    entry_point = _u32(data, optional + 16)
    image_base = _u32(data, optional + 28)

    actual = (machine, section_count, timestamp, optional_magic, entry_point, image_base)
    expected = (
        EXPECTED_MACHINE,
        EXPECTED_SECTION_COUNT,
        EXPECTED_TIMESTAMP,
        EXPECTED_OPTIONAL_MAGIC,
        EXPECTED_ENTRY_POINT,
        EXPECTED_IMAGE_BASE,
    )
    labels = ("CPU 架構", "Section 數量", "PE 時間戳記", "Optional Header 類型", "Entry Point", "ImageBase")
    for label, got, want in zip(labels, actual, expected):
        if got != want:
            raise PatchError(f"{label}不符：讀到 0x{got:X}，預期 0x{want:X}。")


def _check_byte_patch_sites(data: bytes) -> None:
    current = [data[offset:offset + len(old)] for offset, old, _new, _desc in BYTE_PATCHES]
    originals = [old for _offset, old, _new, _desc in BYTE_PATCHES]
    replacements = [new for _offset, _old, new, _desc in BYTE_PATCHES]
    if current == replacements:
        raise PatchError("這個 JP2.exe 看起來已經套用過 GBK 修改，拒絕重複處理。")
    if current != originals:
        for (offset, old, _new, description), found in zip(BYTE_PATCHES, current):
            if found != old:
                raise PatchError(
                    f"修改位置 0x{offset:X} 的原始位元組不符（{description}）。\n"
                    f"讀到：{found.hex(' ').upper()}；預期：{old.hex(' ').upper()}。"
                )


def _check_dynamic_prompt_sites(data: bytes) -> None:
    current = [data[offset:offset + len(old)] for offset, old, _new, _desc in DYNAMIC_PROMPT_PATCHES]
    originals = [old for _offset, old, _new, _desc in DYNAMIC_PROMPT_PATCHES]
    replacements = [new for _offset, _old, new, _desc in DYNAMIC_PROMPT_PATCHES]
    if current == replacements:
        raise PatchError("顯示設定流程文字看起來已經轉成 GBK，拒絕重複處理。")
    if current != originals:
        for (offset, old, _new, description), found in zip(DYNAMIC_PROMPT_PATCHES, current):
            if found != old:
                raise PatchError(
                    f"動態提示字串位置 0x{offset:X} 的原始內容不符（{description}）。\n"
                    f"讀到：{found.hex(' ').upper()}；預期：{old.hex(' ').upper()}。"
                )


def _read_var(data: bytes, pos: int) -> tuple[str, str | bytes, int]:
    """Read a DLGTEMPLATE variable field: empty, ordinal, or UTF-16 string."""
    if pos + 2 > len(data):
        raise PatchError("Dialog 資源格式錯誤：字串欄位超出範圍。")
    first = _u16(data, pos)
    if first == 0:
        return "empty", "", pos + 2
    if first == 0xFFFF:
        if pos + 4 > len(data):
            raise PatchError("Dialog 資源格式錯誤：ordinal 欄位不完整。")
        return "ordinal", data[pos:pos + 4], pos + 4

    end = pos
    chars: list[str] = []
    while end + 2 <= len(data):
        unit = _u16(data, end)
        end += 2
        if unit == 0:
            return "string", "".join(chars), end
        chars.append(chr(unit))
    raise PatchError("Dialog 資源格式錯誤：UTF-16 字串缺少結尾。")


def _encode_var(kind: str, value: str | bytes) -> bytes:
    if kind == "empty":
        return b"\0\0"
    if kind == "ordinal":
        if not isinstance(value, bytes):
            raise PatchError("內部錯誤：ordinal 欄位資料無效。")
        return value
    if not isinstance(value, str) or "\0" in value:
        raise PatchError("翻譯字串包含無效的 NUL 字元。")
    return value.encode("utf-16le") + b"\0\0"


def _translate_var(kind: str, value: str | bytes) -> tuple[bytes, bool]:
    if kind != "string" or not isinstance(value, str):
        return _encode_var(kind, value), False
    translated = DIALOG_TRANSLATIONS.get(value, value)
    return _encode_var("string", translated), translated != value


def rewrite_dialog_template(template: bytes) -> tuple[bytes, int]:
    """Rewrite only text fields in a standard (non-extended) Win32 dialog template."""
    if len(template) < 18:
        raise PatchError("Dialog 資源過短。")

    style = _u32(template, 0)
    item_count = _u16(template, 8)
    out = bytearray(template[:18])
    pos = 18
    changed = 0

    # Menu, window class, title.
    for _field in range(3):
        kind, value, pos = _read_var(template, pos)
        encoded, did_change = _translate_var(kind, value)
        out.extend(encoded)
        changed += int(did_change)

    # DS_SETFONT: point size followed by the UTF-16 font face.
    if style & 0x40:
        if pos + 2 > len(template):
            raise PatchError("Dialog 資源格式錯誤：字型大小欄位不完整。")
        out.extend(template[pos:pos + 2])
        pos += 2
        kind, value, pos = _read_var(template, pos)
        encoded, did_change = _translate_var(kind, value)
        out.extend(encoded)
        changed += int(did_change)

    for _ in range(item_count):
        pos = _align(pos, 4)
        aligned = _align(len(out), 4)
        out.extend(b"\0" * (aligned - len(out)))
        if pos + 18 > len(template):
            raise PatchError("Dialog 資源格式錯誤：控制項範本不完整。")
        out.extend(template[pos:pos + 18])
        pos += 18

        # Control class and caption.
        for _field in range(2):
            kind, value, pos = _read_var(template, pos)
            encoded, did_change = _translate_var(kind, value)
            out.extend(encoded)
            changed += int(did_change)

        if pos + 2 > len(template):
            raise PatchError("Dialog 資源格式錯誤：控制項附加資料長度不完整。")
        extra_size = _u16(template, pos)
        if pos + 2 + extra_size > len(template):
            raise PatchError("Dialog 資源格式錯誤：控制項附加資料超出範圍。")
        out.extend(template[pos:pos + 2 + extra_size])
        pos += 2 + extra_size

    # Resource templates may include trailing alignment padding. Preserve it.
    out.extend(template[pos:])
    return bytes(out), changed


def _read_section_table(data: bytes) -> tuple[int, int, int, int, list[dict[str, int | str]]]:
    pe = _u32(data, 0x3C)
    section_count = _u16(data, pe + 6)
    optional_size = _u16(data, pe + 20)
    optional = pe + 24
    magic = _u16(data, optional)
    if magic != 0x10B:
        raise PatchError("只支援 PE32（32 位元）執行檔。")
    data_directory = optional + 96
    section_table = optional + optional_size
    sections: list[dict[str, int | str]] = []
    for index in range(section_count):
        p = section_table + index * 40
        name = data[p:p + 8].split(b"\0", 1)[0].decode("ascii", errors="replace")
        sections.append({
            "header": p,
            "name": name,
            "virtual_size": _u32(data, p + 8),
            "virtual_address": _u32(data, p + 12),
            "raw_size": _u32(data, p + 16),
            "raw_pointer": _u32(data, p + 20),
        })
    return optional, data_directory, section_table, _u32(data, optional + 36), sections


def _rva_to_offset(rva: int, sections: list[dict[str, int | str]]) -> int:
    for section in sections:
        start = int(section["virtual_address"])
        span = max(int(section["virtual_size"]), int(section["raw_size"]))
        if start <= rva < start + span:
            delta = rva - start
            if delta >= int(section["raw_size"]):
                return -1
            return int(section["raw_pointer"]) + delta
    return -1


def _resource_name(data: bytes, root: int, raw_name: int) -> int | str:
    if raw_name & 0x80000000:
        pos = root + (raw_name & 0x7FFFFFFF)
        if pos + 2 > len(data):
            raise PatchError("PE 資源名稱指標超出範圍。")
        count = _u16(data, pos)
        end = pos + 2 + count * 2
        if end > len(data):
            raise PatchError("PE 資源名稱資料不完整。")
        return data[pos + 2:end].decode("utf-16le")
    return raw_name & 0xFFFF


def _walk_resource_leaves(data: bytes, root: int) -> list[tuple[tuple[int | str, ...], int]]:
    leaves: list[tuple[tuple[int | str, ...], int]] = []
    visited: set[int] = set()

    def walk(relative: int, path: tuple[int | str, ...], depth: int) -> None:
        if depth > 4 or relative in visited:
            raise PatchError("PE 資源目錄結構無效或包含循環。")
        visited.add(relative)
        directory = root + relative
        if directory < 0 or directory + 16 > len(data):
            raise PatchError("PE 資源目錄超出檔案範圍。")
        entry_count = _u16(data, directory + 12) + _u16(data, directory + 14)
        if directory + 16 + entry_count * 8 > len(data):
            raise PatchError("PE 資源目錄項目不完整。")
        for index in range(entry_count):
            entry = directory + 16 + index * 8
            name = _resource_name(data, root, _u32(data, entry))
            target = _u32(data, entry + 4)
            next_path = path + (name,)
            if target & 0x80000000:
                walk(target & 0x7FFFFFFF, next_path, depth + 1)
            else:
                data_entry_offset = root + (target & 0x7FFFFFFF)
                if data_entry_offset + 16 > len(data):
                    raise PatchError("PE 資源資料項目超出檔案範圍。")
                leaves.append((next_path, data_entry_offset))
        visited.remove(relative)

    walk(0, (), 0)
    return leaves


def _patch_dialog_resources(data: bytes) -> tuple[bytes, int, int]:
    """Append translated dialog templates to .rsrc and retarget their data entries."""
    optional, data_directory, _section_table, _size_headers, sections = _read_section_table(data)
    rsrc = next((section for section in sections if section["name"] == ".rsrc"), None)
    if rsrc is None:
        raise PatchError("找不到 .rsrc 資源區，無法翻譯設定視窗。")

    resource_rva = _u32(data, data_directory + 16)
    resource_size = _u32(data, data_directory + 20)
    root = _rva_to_offset(resource_rva, sections)
    if root < 0:
        raise PatchError("PE 資源目錄 RVA 無法對應到檔案位置。")

    target_ids = set(DIALOG_IDS_TO_TRANSLATE)
    target_entries: dict[int, int] = {}
    for path, data_entry_offset in _walk_resource_leaves(data, root):
        if len(path) != 3 or path[0] != 5:
            continue
        resource_id, language_id = path[1], path[2]
        if isinstance(resource_id, int) and isinstance(language_id, int):
            if resource_id in target_ids and language_id == DIALOG_LANGUAGE_ID:
                if resource_id in target_entries:
                    raise PatchError(f"Dialog ID {resource_id} 出現重複語系資源。")
                target_entries[resource_id] = data_entry_offset

    missing = sorted(target_ids - set(target_entries))
    if missing:
        raise PatchError(f"找不到預期的日文 Dialog 資源：{missing}")

    raw_pointer = int(rsrc["raw_pointer"])
    raw_size = int(rsrc["raw_size"])
    virtual_address = int(rsrc["virtual_address"])
    if raw_pointer + raw_size != len(data):
        raise PatchError(".rsrc 不是檔案最後一個區段，為避免覆蓋附加資料而停止。")

    file_alignment = _u32(data, optional + 36)
    section_alignment = _u32(data, optional + 32)
    if not file_alignment or file_alignment & (file_alignment - 1):
        raise PatchError("PE FileAlignment 無效。")
    if not section_alignment or section_alignment & (section_alignment - 1):
        raise PatchError("PE SectionAlignment 無效。")

    # Apply resource data-entry updates after all allocations are known.
    result = bytearray(data)
    appended = bytearray()
    changed_strings = 0
    for resource_id in sorted(target_ids):
        data_entry = target_entries[resource_id]
        old_rva = _u32(data, data_entry)
        old_size = _u32(data, data_entry + 4)
        old_offset = _rva_to_offset(old_rva, sections)
        template = data[old_offset:old_offset + old_size]
        translated, count = rewrite_dialog_template(template)
        aligned = _align(len(appended), 4)
        appended.extend(b"\0" * (aligned - len(appended)))
        new_relative = raw_size + len(appended)
        new_rva = virtual_address + new_relative
        struct.pack_into("<II", result, data_entry, new_rva, len(translated))
        appended.extend(translated)
        changed_strings += count

    if changed_strings < len(target_ids):
        raise PatchError("設定視窗翻譯數量不足，停止輸出。")

    new_virtual_size = raw_size + len(appended)
    new_raw_size = _align(new_virtual_size, file_alignment)
    padding = new_raw_size - new_virtual_size
    result.extend(appended)
    result.extend(b"\0" * padding)

    section_header = int(rsrc["header"])
    old_raw_size = int(rsrc["raw_size"])
    struct.pack_into("<I", result, section_header + 8, new_virtual_size)
    struct.pack_into("<I", result, section_header + 16, new_raw_size)

    # Keep PE aggregate sizes and the resource data-directory extent consistent.
    old_initialized = _u32(data, optional + 8)
    struct.pack_into("<I", result, optional + 8, old_initialized + (new_raw_size - old_raw_size))
    struct.pack_into("<I", result, data_directory + 20, new_virtual_size)
    max_image_end = max(
        int(section["virtual_address"]) + (
            new_virtual_size if section["name"] == ".rsrc" else max(int(section["virtual_size"]), int(section["raw_size"]))
        )
        for section in sections
    )
    struct.pack_into("<I", result, optional + 56, _align(max_image_end, section_alignment))

    # Final sanity checks on every redirected resource payload.
    for resource_id in sorted(target_ids):
        entry = target_entries[resource_id]
        rva = _u32(result, entry)
        size = _u32(result, entry + 4)
        offset = raw_pointer + (rva - virtual_address)
        if offset < raw_pointer + raw_size or offset + size > len(result):
            raise PatchError(f"Dialog ID {resource_id} 的新資源位置驗證失敗。")
        _rewritten, verify_count = rewrite_dialog_template(bytes(result[offset:offset + size]))
        if verify_count != 0:
            raise PatchError(f"Dialog ID {resource_id} 仍有未翻譯項目。")

    return bytes(result), changed_strings, len(target_ids)


def patch_bytes(data: bytes, *, require_exact_source: bool = True, patch_dialogs: bool = True) -> bytes:
    """Return patched EXE bytes. Strict mode accepts only the repository's exact JP2.exe."""
    if len(data) != EXPECTED_SIZE:
        raise PatchError(f"檔案大小不符：{len(data):,} bytes；預期 {EXPECTED_SIZE:,} bytes。")
    _validate_pe(data)

    resolver = data[RESOLVER_CALL_OFFSET:RESOLVER_CALL_OFFSET + len(EXPECTED_RESOLVER_CALL)]
    if resolver == BROKEN_HARDCODED_CP936:
        raise PatchError("偵測到已知錯誤版本：原本的字碼頁選擇函式已被改成固定 CP936。\n此版本可能影響自訂人名等輸入路徑，不支援繼續修改。")
    if resolver != EXPECTED_RESOLVER_CALL:
        raise PatchError("JP2.exe 的字碼頁解析函式呼叫不符，為避免破壞自訂人名及其他編碼路徑，已停止修改。")

    _check_byte_patch_sites(data)
    _check_dynamic_prompt_sites(data)
    if require_exact_source:
        actual_hash = git_blob_sha1(data)
        if actual_hash.lower() != EXPECTED_GIT_BLOB_SHA1:
            raise PatchError(
                "檔案雖然通過部分 PE／位元組檢查，但 Git blob SHA-1 不符。\n"
                f"讀到：{actual_hash}\n預期：{EXPECTED_GIT_BLOB_SHA1}\n"
                "請使用專案 test/JP2.exe 的原始檔，不要使用其他日版或已修改版本。"
            )

    result = bytearray(data)
    for offset, _old, new, _description in BYTE_PATCHES:
        result[offset:offset + len(new)] = new
    for offset, _old, new, _description in DYNAMIC_PROMPT_PATCHES:
        result[offset:offset + len(new)] = new

    if result[RESOLVER_CALL_OFFSET:RESOLVER_CALL_OFFSET + 5] != EXPECTED_RESOLVER_CALL:
        raise PatchError("內部驗證失敗：字碼頁解析函式呼叫遭到改動。")

    if patch_dialogs:
        patched, _changed_strings, _dialog_count = _patch_dialog_resources(bytes(result))
        return patched
    return bytes(result)


def patch_file(source_path: Path | str, output_path: Path | str) -> Path:
    """Patch source_path into a new file; never overwrite an existing file."""
    source = Path(source_path).expanduser().resolve()
    output = Path(output_path).expanduser().resolve()
    if source == output:
        raise PatchError("輸出路徑不能與來源 EXE 相同，原始檔不會被覆蓋。")
    if not source.is_file():
        raise PatchError(f"找不到來源檔案：{source}")
    if output.exists():
        raise PatchError(f"輸出檔已存在，為避免覆蓋而停止：{output}")
    if not output.parent.is_dir():
        raise PatchError(f"輸出資料夾不存在：{output.parent}")

    original = source.read_bytes()
    patched = patch_bytes(original, require_exact_source=True, patch_dialogs=True)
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
        raise PatchError(f"輸出檔已存在，沒有覆蓋：{output}") from exc
    except OSError as exc:
        try:
            output.unlink(missing_ok=True)
        except OSError:
            pass
        raise PatchError(f"寫入輸出檔失敗：{exc}") from exc
    finally:
        if fd is not None:
            os.close(fd)
    return output


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="將指定版本日版 JP2.exe 修改為 GBK 劇本支援及正體中文設定視窗。")
    parser.add_argument("source", type=Path, help="專案 test/JP2.exe 原始檔")
    parser.add_argument("output", type=Path, help="新輸出檔，例如 JP2_GBK_TC.exe（不得已存在）")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    _configure_console_encoding()
    args = _build_parser().parse_args(argv)
    try:
        output = patch_file(args.source, args.output)
    except (PatchError, OSError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[OK] 已輸出：{output}")
    print("[INFO] GBK 位元組修正及五個動態人名標記已套用。")
    print(f"[INFO] 已將 {len(DYNAMIC_PROMPT_PATCHES)} 段顯示設定流程文字轉成 GBK（CP936）。")
    print(f"[INFO] 已翻譯 {len(DIALOG_IDS_TO_TRANSLATE)} 個 Dialog 資源，保留 UTF-16 LE。")
    print("[INFO] 原始字碼頁解析函式、對話框控制項 ID 與配置均保留。")
    print("[INFO] 原始 JP2.exe 未修改。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
