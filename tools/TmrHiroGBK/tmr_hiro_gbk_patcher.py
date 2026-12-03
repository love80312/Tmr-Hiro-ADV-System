#!/usr/bin/env python3
"""Tmr-Hiro ADV System GBK compatibility patcher (signature/resource based)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

APP_NAME = "Tmr-Hiro GBK Patcher"
APP_VERSION = "0.2.0"

CODEPAGE_CALL_SUFFIX = bytes.fromhex("8B D8 59 3B 1D")
CODEPAGE_ROUTINE_PREFIX = bytes.fromhex("8B 44 24 04 83 25")
TWB_TABLE_MARKER = b"TWB_AUTO\x00\x00\x00\x00TWB_CLOSE\x00\x00\x00"
TWB_TABLE_SENTINEL = bytes.fromhex("78 00 00 00")
PUNCTUATION_MAP = {
    bytes.fromhex("81 40"): bytes.fromhex("A1 A1"),
    bytes.fromhex("81 69"): bytes.fromhex("A3 A8"),
    bytes.fromhex("81 75"): bytes.fromhex("A1 B8"),
    bytes.fromhex("81 6A"): bytes.fromhex("A3 A9"),
    bytes.fromhex("81 76"): bytes.fromhex("A1 B9"),
}
FONT_ARG_PREFIX = bytes.fromhex("8B 46 78 57 6A 01 6A 04 6A 00 6A 00 68")
FONT_ARG_SUFFIX = bytes.fromhex(
    "00 00 00 6A 00 6A 00 6A 00 8B CB 50 6A 00 6A 00 D1 F9 51 53 FF 15"
)

# 五個動態文字標記；整組位於相鄰的 DWORD 槽位，可跨不同 EXE 版本搜尋。
NAME_TOKEN_OLD = (
    bytes.fromhex("81 90 83 C3"),  # $epsilon
    bytes.fromhex("81 90 83 C2"),  # $delta
    bytes.fromhex("81 90 83 C1"),  # $gamma
    bytes.fromhex("81 90 83 C0"),  # $beta (custom name)
    bytes.fromhex("81 90 83 BF"),  # $alpha
)
NAME_TOKEN_NEW = (
    bytes.fromhex("A1 E7 A6 C5"),
    bytes.fromhex("A1 E7 A6 C4"),
    bytes.fromhex("A1 E7 A6 C3"),
    bytes.fromhex("A1 E7 A6 C2"),
    bytes.fromhex("A1 E7 A6 C1"),
)
NAME_TOKEN_OLD_GROUP = b"".join(x + b"\x00" * 4 for x in NAME_TOKEN_OLD)
NAME_TOKEN_NEW_GROUP = b"".join(x + b"\x00" * 4 for x in NAME_TOKEN_NEW)

# Dialog resources shared by the known engine builds. 135 is absent in the oldest build.
DIALOG_TARGET_IDS = (
    103, 104, 115, 116, 118, 119, 120, 121, 122, 124, 125, 126,
    127, 128, 129, 130, 131, 132, 133, 134, 135,
)
DIALOG_REQUIRED_IDS = set(DIALOG_TARGET_IDS) - {135}
DIALOG_LANGUAGE_ID = 1041

DIALOG_TRANSLATIONS = {
    # Custom-name dialogs
    "名前の入力": "姓名設定",
    "決定": "確定",
    "デフォルト": "預設值",
    "主人公の名前を設定してください。（全角5文字）": "請設定主角姓名（全形 5 字）。",
    "主人公の名前を設定してください。\n（全角5文字）": "請設定主角姓名。\n（全形 5 字）",
    "氏": "姓",
    "名": "名",
    "朝霞からの呼び名": "朝霞對主角的稱呼",
    "月乃からの呼び名": "月乃對主角的稱呼",
    "夕希からの呼び名": "夕希對主角的稱呼",
    "渾名": "暱稱",
    "渾名１": "暱稱 1",
    "渾名２": "暱稱 2",
    # Protagonist catchphrase dialog
    "主人公のきめ台詞": "主角的招牌台詞",
    "デフォルトに戻す": "恢復預設值",
    "主人公のきめ台詞を設定してください。（全角12文字）": "請設定主角的招牌台詞（全形 12 字）。",
    "１行目": "第一行",
    "２行目": "第二行",
    # Display/config dialogs
    "描画設定": "顯示設定",
    "ウィンドウ解像度設定": "視窗解析度設定",
    "画像の描画処理設定": "圖片繪製處理設定",
    "サムネイルの取得設定": "縮圖載入設定",
    "ウィンドウの拡縮処理設定": "視窗縮放處理設定",
    "フルスクリーンの処理設定": "全螢幕處理設定",
    "設定完了の確認": "設定完成確認",
    "画像の取得処理設定": "圖片載入處理設定",
    "フルスクリーンタイプ設定": "全螢幕顯示類型設定",
    "設定": "設定",
    "現在選択されているフォント": "目前選取的字型",
    "選択できるフォントリスト": "可選擇的字型清單",
    "フォントの大きさ": "字型大小",
    "ｷｬﾝｾﾙ": "取消",
    "次へ": "下一步",
    "戻る": "上一步",
    "完了": "完成",
    "画像の描画タイプ": "圖片繪製類型",
    "画像の取得タイプ": "圖片載入類型",
    "サムネイルの取得タイプ": "縮圖載入類型",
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
    "画像を描画する処理タイプの設定を行ってください。": "請選擇圖片繪製方式。",
    "サムネイルを作成する際の処理タイプの設定を行ってください。": "請選擇縮圖建立方式。",
    "ウィンドウを拡縮する際の処理タイプの設定を行ってください。\n※Windows Vista/7 は、タイプ２ を選択しないと画像が、\n   ぎざぎざに表示されることがあります": (
        "請選擇視窗縮放方式。\n※Windows Vista／7 若未選擇「類型 2」，\n圖片可能會出現鋸齒。"
    ),
    "フルスクリーン化をする時の処理タイプの設定を行ってください。": "請選擇全螢幕顯示方式。",
    "次回起動時にも画面表示設定ダイアログを表示する。": "下次啟動時仍顯示畫面設定視窗。",
    "設定された内容で、ゲームを起動しますが、よろしいでしょうか？": "將依照目前設定啟動遊戲，確定嗎？",
    "画像の取得タイプの設定を行ってください。": "請設定圖片載入方式。",
    "表示描画タイプ決定": "確定顯示方式",
    "画像描画の方法が４タイプあります。\n一番適切な表示タイプを選択して下さい。": (
        "圖片繪製方式共有四種。\n請選擇最合適的顯示方式。"
    ),
    "サンプル画面表示": "顯示範例畫面",
    "Static": "提示",
    "はい": "是",
    "いいえ": "否",
}

# Runtime engine UI strings stored as CP932 NUL-terminated strings in .data.
# Exact source text is used as the signature; no version-specific file offsets.
DYNAMIC_PROMPT_TEXTS = (
    ("画面上にキャラクターと背景が正常に表示されていますか？　表示されていたら『はい』ボタンを、表示されていなければ『いいえ』ボタンをクリックしてください。",
     "畫面上的角色與背景是否都能正常顯示？若能正常顯示，請按「是」；若無法正常顯示，請按「否」。"),
    ("ディスプレイ設定はこれで終了です。　この設定でよろしいですか？\n※『いいえ』の場合は再設定を行います。",
     "顯示設定已完成。要使用目前的設定嗎？\n※選擇「否」將重新進行設定。"),
    ("画面を設定選択画面に戻ります。", "返回畫面設定選擇頁面。"),
    ("画面クオリティの設定を行います。\n画面のクオリティ設定時に、一時的にフル画面モードになり、画面がちらつくことがありますので、ご注意ください。",
     "接下來將設定畫面品質。\n設定時畫面可能會暫時切換為全螢幕並閃爍，請留意。"),
    ("次回起動設定を選択してください。", "請選擇下次啟動時的設定。"),
    ("次回起動時にも画面表示設定ダイアログを表示しますか？\n現在正常に表示されている場合は必要ありません。\n※コンフィグ画面で再表示する設定が可能です",
     "下次啟動時也要顯示畫面設定視窗嗎？\n如果目前畫面顯示正常，就不需要再次設定。\n※也可以在設定畫面中重新開啟此視窗。"),
    ("フルスクリーン処理設定を選択してください。\u3000\u3000\u3000\u3000タイプ１：ディスプレイの解像度を変更ます。\u3000\u3000\u3000\u3000タイプ２：画像を画面サイズに拡大します。",
     "請選擇全螢幕處理方式。\n類型 1：變更顯示器解析度。\n類型 2：將圖片放大至畫面尺寸。"),
    ("画面の左上にサムネイル画像が正常に表示されていますか？", "畫面左上角的縮圖是否正常顯示？"),
    ("サムネイル取得テスト。", "縮圖取得測試。"),
    ("システム画面は正常に表示されていますか？", "系統畫面是否正常顯示？"),
    ("システム画面表示テスト。", "系統畫面顯示測試。"),
    ("画面上に背景とロゴが正常に表示されていますか？", "畫面上的背景與標誌是否正常顯示？"),
    ("解像度を選択後『解像度の切り替え』ボタンをクリックし、解像度を設定してください。解像度を設定したら、『次へ』ボタンをクリックしてください。",
     "選擇解析度後，按下「套用解析度」按鈕即可設定。\n設定完成後，請按「下一步」。"),
    ("これから、画像処理のテストを行います。\n画面上に、背景・ロゴ・テキストウィンドウ・テキストが表示されます。\nこれから行う設定できれいに表示されるものを選択してください。",
     "接下來將進行圖片處理測試。\n畫面上會顯示背景、標誌、文字視窗及文字。\n請選擇能讓這些內容顯示最清晰的設定。"),
    ("ディスプレイ設定を行いますか？\n\n※『はい』を選択されますと、描画設定は初期化されますのでご注意ください。",
     "要進行顯示設定嗎？\n\n※請注意：選擇「是」後，繪圖設定將會恢復預設值。"),
    ("タイプ３（標準）", "類型 3（標準）"),
    ("タイプ１", "類型 1"),
    ("タイプ３", "類型 3"),
    ("タイプ２", "類型 2"),
    ("タイプ１（標準）", "類型 1（標準）"),
    ("タイプ９", "類型 9"),
    ("タイプ８", "類型 8"),
    ("タイプ７", "類型 7"),
    ("タイプ６", "類型 6"),
    ("タイプ５", "類型 5"),
    ("タイプ４", "類型 4"),
    ("タイプ１０", "類型 10"),
    # Additional engine error messages and setting-status strings shared by all four builds.
    ("解像度の変更に失敗しました。", "解析度變更失敗。"),
    ("設定できる解像度がありませんでした。", "沒有可用的解析度設定。"),
    ("解像度のリセットに失敗しました。", "解析度重設失敗。"),
    ("DirectXのオブジェクトの取得に失敗しました。\nDirect3D が処理を行うのに十分なディスプレイ メモリがありません。",
     "無法取得 DirectX 物件。\nDirect3D 沒有足夠的顯示記憶體可供處理。"),
    ("ディスプレイモードの取得に失敗しました。", "無法取得顯示模式。"),
    ("ウィンドウの作成に失敗しました。", "視窗建立失敗。"),
    ("台詞が正しく設定されていません。\nそれぞれ全角１２文字以内で設定してください。",
     "招牌台詞設定不正確。\n請將每行限制在全形 12 字以內。"),
    ("名前が正しく設定されていません。\n全角５文字以内で設定してください。",
     "姓名設定不正確。\n請限制在全形 5 字以內。"),
    ("設定処理番号                  [ %d ]\n", "設定程序編號 [ %d ]\n"),
    ("フルスクリーンの処理タイプ。  [ %d ]\n", "全螢幕處理類型 [ %d ]\n"),
    ("ウィンドウの拡縮の処理タイプ。[ %d ]\n", "視窗縮放處理類型 [ %d ]\n"),
    ("サムネイルの取得タイプ。      [ %d ]\n", "縮圖載入類型 [ %d ]\n"),
    ("画面の取得タイプ。            [ %d ]\n", "畫面載入類型 [ %d ]\n"),
    ("画面描画タイプ。              [ %d ]\n", "畫面繪製類型 [ %d ]\n"),
    ("画面設定をここに書き出します。\n", "畫面設定內容會輸出在這裡。\n"),    ("[ %s ]を終了してもよろしいですか？", "要結束 [ %s ] 嗎？"),
    ("このプログラムはすでに起動されています。", "此程式已經啟動。"),
    ("セーブファイルを作成できませんでした", "無法建立存檔檔案。"),
    ("ゲームディスクを確認できませんでした。\nゲームを終了いたします。", "無法確認遊戲光碟。\n遊戲即將結束。"),
    ("ゲームディスクをドライブに入れてください。", "請將遊戲光碟放入光碟機。"),
    ("お使いのOSは、< Windows Server 2003 %s - %dBit >です。\n", "您的作業系統為 < Windows Server 2003 %s - %d 位元 >。\n"),
    ("お使いのOSは、< Windows NT 4.0 以前 %s >です。\n", "作業系統為 < Windows NT 4.0 之前 %s >。\n"),
    ("DirectXのオブジェクトの作成に失敗しました。", "無法建立 DirectX 物件。"),
    ("エラー", "錯誤"),
    ("DirectXのオブジェクトの取得に失敗しました。\n要求されたデバイスの種類が無効です。", "無法取得 DirectX 物件。\n要求的裝置類型無效。"),
    ("DirectXのオブジェクトの取得に失敗しました。\nメソッドの呼び出しが無効です。", "無法取得 DirectX 物件。\n方法呼叫無效。"),
    ("DirectX のスプライトの作成に失敗しました。", "無法建立 DirectX Sprite。"),
    ("DirectXのデバイスの作成に失敗しました。", "無法建立 DirectX 裝置。"),
    ("グラフィックボードの動作スペックを満たしておりません。\n画像表示に不具合が発生することがあります。", "顯示卡未達最低需求規格。\n畫面顯示可能發生異常。"),
    ("初期化エラー", "初始化錯誤"),
    ("リセット失敗 (D3DERR_DEVICELOST)\n", "重設失敗 (D3DERR_DEVICELOST)\n"),
    ("リセット失敗 (D3DERR_DEVICENOTRESET)\n", "重設失敗 (D3DERR_DEVICENOTRESET)\n"),
    ("リセット失敗 (D3DERR_NOTAVAILABLE)\n", "重設失敗 (D3DERR_NOTAVAILABLE)\n"),
    ("リセット失敗 (%08X)\n", "重設失敗 (%08X)\n"),
    ("スクリプトの最終端に到達しました。\n先頭から開始します。", "已到達腳本末端。\n從開頭重新開始。"),
    ("DirectX の初期化に失敗しました。", "DirectX 初始化失敗。"),
    ("スクリプトの初期化に失敗しました", "腳本初始化失敗。"),
    ("現在のお客さまのＰＣ環境では本ゲームが正しく動作しないため、プログラムを終了します。よろしいですか？", "目前的電腦環境無法正確執行本遊戲，是否結束程式？"),
    ("メール アドレス       : %s\n", "電子郵件地址：%s\n"),
    ("ホームページ アドレス : http://%s\n", "官方網站網址：http://%s\n"),
    ("サポート先アドレス\n", "支援聯絡地址\n"),
)


class PatcherError(Exception):
    pass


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


@dataclass
class PEImage:
    data: bytes
    machine: int
    is_pe32_plus: bool
    image_base: int
    sections: list[Section]
    import_rva: int
    import_size: int
    pe_offset: int
    optional_offset: int
    optional_size: int
    section_table_offset: int

    @classmethod
    def parse(cls, data: bytes) -> "PEImage":
        if len(data) < 0x40 or data[:2] != b"MZ":
            raise PatcherError("不是有效的 Windows PE 執行檔。")
        pe = _u32(data, 0x3C)
        if pe + 24 > len(data) or data[pe:pe + 4] != b"PE\x00\x00":
            raise PatcherError("PE 標頭無效。")
        machine, section_count = _u16(data, pe + 4), _u16(data, pe + 6)
        optional_size = _u16(data, pe + 20)
        optional = pe + 24
        if optional + optional_size > len(data):
            raise PatcherError("Optional Header 超出範圍。")
        magic = _u16(data, optional)
        if magic not in (0x10B, 0x20B):
            raise PatcherError("不支援的 PE Optional Header。")
        is_plus = magic == 0x20B
        image_base = _u64(data, optional + 24) if is_plus else _u32(data, optional + 28)
        dd = optional + (112 if is_plus else 96)
        if dd + 24 > optional + optional_size:
            raise PatcherError("PE Data Directory 不完整。")
        import_rva, import_size = _u32(data, dd + 8), _u32(data, dd + 12)
        table = optional + optional_size
        if table + section_count * 40 > len(data):
            raise PatcherError("Section Table 超出檔案範圍。")
        sections = []
        for i in range(section_count):
            p = table + i * 40
            sections.append(Section(
                data[p:p + 8].split(b"\0", 1)[0].decode("ascii", errors="replace"),
                _u32(data, p + 8), _u32(data, p + 12), _u32(data, p + 16),
                _u32(data, p + 20), _u32(data, p + 36),
            ))
        return cls(data, machine, is_plus, image_base, sections, import_rva,
                   import_size, pe, optional, optional_size, table)

    def rva_to_offset(self, rva: int, size: int = 1) -> int:
        for sec in self.sections:
            span = max(sec.virtual_size, sec.raw_size)
            if sec.virtual_address <= rva and rva + size <= sec.virtual_address + span:
                delta = rva - sec.virtual_address
                if delta + size > sec.raw_size:
                    raise PatcherError(f"RVA 0x{rva:X} 位於未寫入區段。")
                off = sec.raw_offset + delta
                if off < 0 or off + size > len(self.data):
                    raise PatcherError("RVA 對應位置超出檔案。")
                return off
        raise PatcherError(f"找不到 RVA 0x{rva:X}。")

    def find_import_iat(self, dll: str, api: str) -> int:
        if self.is_pe32_plus or not self.import_rva or not self.import_size:
            raise PatcherError("缺少支援的 PE32 Import Directory。")
        start = self.rva_to_offset(self.import_rva, min(self.import_size, 20))
        for i in range(min(self.import_size // 20 + 1, 4096)):
            p = start + i * 20
            if p + 20 > len(self.data):
                break
            oft, name_rva, ft = _u32(self.data, p), _u32(self.data, p + 12), _u32(self.data, p + 16)
            if not (oft or name_rva or ft):
                break
            dll_name = _read_c_string(self.data, self.rva_to_offset(name_rva), 260).decode("ascii", "replace").upper()
            if dll_name != dll.upper():
                continue
            lookup = self.rva_to_offset(oft or ft, 4)
            for j in range(8192):
                q = lookup + j * 4
                if q + 4 > len(self.data):
                    break
                value = _u32(self.data, q)
                if not value:
                    break
                if value & 0x80000000:
                    continue
                name_off = self.rva_to_offset(value, 3)
                n = _read_c_string(self.data, name_off + 2, 512).decode("ascii", "replace")
                if n == api:
                    return ft + j * 4
        raise PatcherError(f"找不到匯入 API：{dll}!{api}")

    def call_sites(self, iat_rva: int) -> list[int]:
        encoded = b"\xFF\x15" + struct.pack("<I", (self.image_base + iat_rva) & 0xFFFFFFFF)
        hits = []
        for sec in self.sections:
            if not sec.executable or not sec.raw_size:
                continue
            p, end = sec.raw_offset, sec.raw_offset + sec.raw_size
            while True:
                found = self.data.find(encoded, p, end)
                if found < 0:
                    break
                hits.append(found)
                p = found + 1
        return hits

    def section_by_name(self, name: str) -> Section:
        found = [s for s in self.sections if s.name == name]
        if len(found) != 1:
            raise PatcherError(f"區段 {name} 命中 {len(found)} 次；必須恰好一個。")
        return found[0]

    def enumerate_resources(self) -> list[dict[str, Any]]:
        dd = self.optional_offset + (112 if self.is_pe32_plus else 96)
        resource_rva, resource_size = _u32(self.data, dd + 16), _u32(self.data, dd + 20)
        if not resource_rva or not resource_size:
            raise PatcherError("找不到 PE Resource Directory。")
        root = self.rva_to_offset(resource_rva, 16)
        leaves: list[dict[str, Any]] = []

        def get_name(raw: int) -> int | str:
            if raw & 0x80000000:
                p = root + (raw & 0x7FFFFFFF)
                length = _u16(self.data, p)
                if p + 2 + length * 2 > len(self.data):
                    raise PatcherError("Resource 名稱資料不完整。")
                return self.data[p + 2:p + 2 + length * 2].decode("utf-16le")
            return raw & 0xFFFF

        def walk(relative: int, path: tuple[int | str, ...], depth: int, ancestors: frozenset[int]) -> None:
            if depth > 4 or relative in ancestors:
                raise PatcherError("Resource Directory 深度或循環異常。")
            p = root + relative
            if p < root or p + 16 > len(self.data):
                raise PatcherError("Resource Directory 超出範圍。")
            count = _u16(self.data, p + 12) + _u16(self.data, p + 14)
            if p + 16 + count * 8 > len(self.data):
                raise PatcherError("Resource Directory entries 不完整。")
            for i in range(count):
                e = p + 16 + i * 8
                name = get_name(_u32(self.data, e))
                target = _u32(self.data, e + 4)
                child_path = path + (name,)
                if target & 0x80000000:
                    walk(target & 0x7FFFFFFF, child_path, depth + 1, ancestors | {relative})
                else:
                    data_entry = root + (target & 0x7FFFFFFF)
                    if data_entry + 16 > len(self.data):
                        raise PatcherError("Resource Data Entry 超出範圍。")
                    rva, size = _u32(self.data, data_entry), _u32(self.data, data_entry + 4)
                    payload = self.rva_to_offset(rva, size) if size else self.rva_to_offset(rva, 1)
                    leaves.append({"path": child_path, "data_entry": data_entry,
                                   "rva": rva, "size": size, "offset": payload})
        walk(0, (), 0, frozenset())
        return leaves


def _u16(data: bytes | bytearray, p: int) -> int:
    if p < 0 or p + 2 > len(data):
        raise PatcherError("WORD 讀取越界。")
    return struct.unpack_from("<H", data, p)[0]


def _u32(data: bytes | bytearray, p: int) -> int:
    if p < 0 or p + 4 > len(data):
        raise PatcherError("DWORD 讀取越界。")
    return struct.unpack_from("<I", data, p)[0]


def _u64(data: bytes | bytearray, p: int) -> int:
    if p < 0 or p + 8 > len(data):
        raise PatcherError("QWORD 讀取越界。")
    return struct.unpack_from("<Q", data, p)[0]


def _read_c_string(data: bytes, offset: int, maximum: int) -> bytes:
    if offset < 0 or offset >= len(data):
        raise PatcherError("C 字串位置超出範圍。")
    end = data.find(b"\0", offset, min(len(data), offset + maximum))
    if end < 0:
        raise PatcherError("C 字串缺少 NUL 結尾。")
    return data[offset:end]


def _offset_to_rva(pe: PEImage, offset: int) -> int:
    for sec in pe.sections:
        if sec.raw_offset <= offset < sec.raw_offset + sec.raw_size:
            return sec.virtual_address + offset - sec.raw_offset
    raise PatcherError(f"檔案偏移 0x{offset:X} 不屬於任何 PE 區段。")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _find_codepage_resolver(pe: PEImage) -> dict[str, Any]:
    if pe.machine != 0x14C or pe.is_pe32_plus:
        raise PatcherError("僅支援 Tmr-Hiro ADV System PE32 x86。")
    acp = pe.find_import_iat("KERNEL32.DLL", "GetACP")
    oemcp = pe.find_import_iat("KERNEL32.DLL", "GetOEMCP")
    for api in ("MultiByteToWideChar", "WideCharToMultiByte", "GetCPInfo"):
        pe.find_import_iat("KERNEL32.DLL", api)
    signature_len = 1 + 4 + len(CODEPAGE_CALL_SUFFIX)
    hits = []
    for sec in pe.sections:
        if not sec.executable or not sec.raw_size:
            continue
        cursor, end = sec.raw_offset, sec.raw_offset + sec.raw_size
        while True:
            at = pe.data.find(b"\xE8", cursor, end)
            if at < 0 or at + signature_len > end:
                break
            if pe.data[at + 5:at + signature_len] == CODEPAGE_CALL_SUFFIX:
                rel = struct.unpack_from("<i", pe.data, at + 1)[0]
                rva = sec.virtual_address + at - sec.raw_offset
                hits.append((at, rva + 5 + rel))
            cursor = at + 1
    if len(hits) != 1:
        raise PatcherError(f"代碼頁解析呼叫特徵命中 {len(hits)} 次；拒絕猜測。")
    call_off, target_rva = hits[0]
    target_off = pe.rva_to_offset(target_rva, 64)
    routine = pe.data[target_off:target_off + 0x90]
    if not routine.startswith(CODEPAGE_ROUTINE_PREFIX):
        raise PatcherError("代碼頁解析函式指紋不符。")
    if b"\xFF\x25" + struct.pack("<I", pe.image_base + oemcp) not in routine[:0x60]:
        raise PatcherError("代碼頁解析函式未參照 GetOEMCP。")
    if b"\xFF\x25" + struct.pack("<I", pe.image_base + acp) not in routine[:0x80]:
        raise PatcherError("代碼頁解析函式未參照 GetACP。")
    if bytes.fromhex("2D A4 03 00 00") not in routine:
        raise PatcherError("缺少 CP932 語系對應流程。")
    return {"call_offset": call_off, "call_rva": _offset_to_rva(pe, call_off),
            "target_offset": target_off, "target_rva": target_rva,
            "length": 0x90, "sha256": sha256_bytes(routine)}


def _locate_font_charset(pe: PEImage) -> dict[str, Any]:
    iat = pe.find_import_iat("GDI32.DLL", "CreateFontA")
    sites = pe.call_sites(iat)
    if len(sites) != 1:
        raise PatcherError(f"CreateFontA 呼叫位置命中 {len(sites)} 次。")
    call = sites[0]
    start = call - (len(FONT_ARG_PREFIX) + 1 + len(FONT_ARG_SUFFIX) - 2)
    expected_iat = struct.pack("<I", pe.image_base + iat)
    old = FONT_ARG_PREFIX + b"\x80" + FONT_ARG_SUFFIX + expected_iat
    new = FONT_ARG_PREFIX + b"\x86" + FONT_ARG_SUFFIX + expected_iat
    current = pe.data[start:start + len(old)]
    if current == old:
        value = 0x80
    elif current == new:
        value = 0x86
    else:
        raise PatcherError("CreateFontA 的 lfCharSet 參數排列不符。")
    return {"offset": start + len(FONT_ARG_PREFIX), "value": value,
            "call_rva": _offset_to_rva(pe, call), "charset_rva": _offset_to_rva(pe, start + len(FONT_ARG_PREFIX))}


def _locate_twb_table(pe: PEImage) -> dict[str, Any]:
    hits = []
    cursor = 0
    while True:
        pos = pe.data.find(TWB_TABLE_MARKER, cursor)
        if pos < 0:
            break
        hits.append(pos)
        cursor = pos + 1
    if len(hits) != 1:
        raise PatcherError(f"TWB_AUTO/TWB_CLOSE 標記命中 {len(hits)} 次。")
    marker = hits[0]
    table = marker + len(TWB_TABLE_MARKER)
    if pe.data[table:table + 4] not in (bytes.fromhex("81 40 00 00"), bytes.fromhex("A1 A1 00 00")):
        raise PatcherError("TWB 標點表起始值不符。")
    sentinel = -1
    for p in range(table, min(len(pe.data) - 3, table + 4 * 64), 4):
        if pe.data[p:p + 4] == TWB_TABLE_SENTINEL:
            sentinel = p
            break
    if sentinel < 0:
        raise PatcherError("找不到 TWB 標點表結尾。")
    slots = {key: [] for key in PUNCTUATION_MAP}
    for p in range(table, sentinel, 4):
        value = pe.data[p:p + 4]
        if value[2:] != b"\0\0":
            continue
        for old, new in PUNCTUATION_MAP.items():
            if value[:2] == old:
                slots[old].append((p, "old"))
            elif value[:2] == new:
                slots[old].append((p, "new"))
    for key, found in slots.items():
        if len(found) != 1:
            raise PatcherError(f"TWB 標點 {key.hex(' ').upper()} 命中 {len(found)} 次。")
    return {"marker": marker, "table": table, "entries": {k: v[0] for k, v in slots.items()}}


def _locate_name_token_group(data: bytes) -> tuple[str, int]:
    old_hits, new_hits = [], []
    p = 0
    while True:
        x = data.find(NAME_TOKEN_OLD_GROUP, p)
        if x < 0:
            break
        old_hits.append(x); p = x + 1
    p = 0
    while True:
        x = data.find(NAME_TOKEN_NEW_GROUP, p)
        if x < 0:
            break
        new_hits.append(x); p = x + 1
    if len(old_hits) == 1 and not new_hits:
        return "old", old_hits[0]
    if len(new_hits) == 1 and not old_hits:
        return "new", new_hits[0]
    raise PatcherError(f"五個動態人名標記組命中原始 {len(old_hits)} 次／GBK {len(new_hits)} 次。")


def _find_all(data: bytes, needle: bytes, start: int, end: int) -> list[int]:
    hits, p = [], start
    while True:
        found = data.find(needle, p, end)
        if found < 0:
            return hits
        hits.append(found)
        p = found + 1


def _dynamic_prompt_plan(pe: PEImage) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    data_sections = [s for s in pe.sections if s.name == ".data" and s.raw_size]
    if not data_sections:
        raise PatcherError("找不到 .data 區段，無法檢查設定流程動態文字。")

    # First collect all exact old/new C-string occurrences. Some short labels (for
    # example "エラー") can also be the suffix of a longer, separately listed
    # message ("初期化エラー"). Keep the standalone occurrence, but do not create
    # overlapping patches for the suffix inside the longer message.
    records: list[dict[str, Any]] = []
    for original_text, translated_text in DYNAMIC_PROMPT_TEXTS:
        try:
            old = original_text.encode("cp932", errors="strict")
            new = translated_text.encode("gbk", errors="strict")
        except UnicodeError as exc:
            raise PatcherError(f"設定流程文字編碼失敗：{exc}") from exc
        if len(new) > len(old):
            raise PatcherError(f"GBK 翻譯超過原字串容量：{original_text[:24]}")
        needle_old, needle_new = old + b"\0", new + b"\0"
        old_hits: list[int] = []
        new_hits: list[int] = []
        for sec in data_sections:
            old_hits.extend(_find_all(pe.data, needle_old, sec.raw_offset, sec.raw_offset + sec.raw_size))
            new_hits.extend(_find_all(pe.data, needle_new, sec.raw_offset, sec.raw_offset + sec.raw_size))
        records.append({
            "original_text": original_text,
            "translated_text": translated_text,
            "old": old,
            "new": new,
            "old_hits": old_hits,
            "new_hits": new_hits,
        })

    all_ranges: list[tuple[int, int, int, str]] = []
    for index, record in enumerate(records):
        for at in record["old_hits"]:
            all_ranges.append((at, at + len(record["old"]) + 1, index, "old"))
        for at in record["new_hits"]:
            all_ranges.append((at, at + len(record["new"]) + 1, index, "new"))

    planned: list[dict[str, Any]] = []
    found_count = 0
    missing: list[str] = []
    total_hits = 0
    for index, record in enumerate(records):
        old_len = len(record["old"]) + 1
        new_len = len(record["new"]) + 1

        def is_nested(at: int, span: int) -> bool:
            end = at + span
            return any(
                other_index != index
                and other_end - other_start > span
                and other_start <= at and end <= other_end
                for other_start, other_end, other_index, _kind in all_ranges
            )

        old_hits = [at for at in record["old_hits"] if not is_nested(at, old_len)]
        new_hits = [at for at in record["new_hits"] if not is_nested(at, new_len)]
        if not old_hits and not new_hits:
            missing.append(record["original_text"][:32])
            continue
        found_count += 1
        total_hits += len(old_hits) + len(new_hits)
        replacement = record["new"] + b"\0" + b"\0" * (len(record["old"]) - len(record["new"]))
        for at in old_hits:
            planned.append({
                "offset": at,
                "old": record["old"] + b"\0",
                "new": replacement,
                "description": f"引擎 UI 字串：{record['original_text'][:32]}",
                "kind": "dynamic",
            })

    planned.sort(key=lambda x: x["offset"])
    for left, right in zip(planned, planned[1:]):
        if left["offset"] + len(left["old"]) > right["offset"]:
            raise PatcherError("設定流程字串修補區間重疊。")
    return planned, {
        "matched_text_kinds": found_count,
        "total_text_kinds": len(DYNAMIC_PROMPT_TEXTS),
        "matched_occurrences": total_hits,
        "version_specific_missing": missing,
    }


def _read_var(data: bytes, pos: int, limit: int) -> tuple[str, str | bytes, int]:
    if pos + 2 > limit:
        raise PatcherError("Dialog 字串欄位超出範圍。")
    first = _u16(data, pos)
    if first == 0:
        return "empty", "", pos + 2
    if first == 0xFFFF:
        if pos + 4 > limit:
            raise PatcherError("Dialog ordinal 欄位不完整。")
        return "ordinal", data[pos:pos + 4], pos + 4
    chars = []
    while pos + 2 <= limit:
        unit = _u16(data, pos)
        pos += 2
        if unit == 0:
            return "string", "".join(chars), pos
        chars.append(chr(unit))
    raise PatcherError("Dialog UTF-16 字串缺少結尾。")


def _encode_var(kind: str, value: str | bytes) -> bytes:
    if kind == "empty":
        return b"\0\0"
    if kind == "ordinal":
        if not isinstance(value, bytes):
            raise PatcherError("Dialog ordinal 資料無效。")
        return value
    if not isinstance(value, str) or "\0" in value:
        raise PatcherError("Dialog 字串含無效 NUL。")
    return value.encode("utf-16le") + b"\0\0"


def _has_japanese(value: str) -> bool:
    return bool(re.search(r"[\u3040-\u30ff]", value))


def rewrite_dialog_template(template: bytes, resource_id: int) -> tuple[bytes, int, list[str]]:
    if len(template) < 18:
        raise PatcherError(f"Dialog {resource_id} 範本過短。")
    style = _u32(template, 0)
    item_count = _u16(template, 8)
    out = bytearray(template[:18])
    pos = 18
    changes = 0
    unresolved: list[str] = []

    def trans_field() -> None:
        nonlocal pos, changes
        kind, value, next_pos = _read_var(template, pos, len(template))
        pos = next_pos
        if kind == "string" and isinstance(value, str):
            translated = DIALOG_TRANSLATIONS.get(value, value)
            if translated != value:
                changes += 1
            elif _has_japanese(value):
                unresolved.append(value)
            out.extend(_encode_var(kind, translated))
        else:
            out.extend(_encode_var(kind, value))

    # Menu, class, title.
    for _ in range(3):
        trans_field()

    # DS_SETFONT: preserve point size and font-face string verbatim.
    if style & 0x40:
        if pos + 2 > len(template):
            raise PatcherError(f"Dialog {resource_id} 字型大小欄位不完整。")
        out.extend(template[pos:pos + 2])
        pos += 2
        kind, value, pos = _read_var(template, pos, len(template))
        out.extend(_encode_var(kind, value))

    for _ in range(item_count):
        pos = (pos + 3) & ~3
        out.extend(b"\0" * ((_align(len(out), 4)) - len(out)))
        if pos + 18 > len(template):
            raise PatcherError(f"Dialog {resource_id} 控制項標頭不完整。")
        out.extend(template[pos:pos + 18])
        pos += 18
        trans_field()  # control class
        trans_field()  # caption
        if pos + 2 > len(template):
            raise PatcherError(f"Dialog {resource_id} creation data 長度缺失。")
        extra = _u16(template, pos)
        if pos + 2 + extra > len(template):
            raise PatcherError(f"Dialog {resource_id} creation data 超出範圍。")
        out.extend(template[pos:pos + 2 + extra])
        pos += 2 + extra
    out.extend(template[pos:])
    return bytes(out), changes, unresolved


def _align(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def _dialog_plan(pe: PEImage) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    leaves = pe.enumerate_resources()
    target_entries: dict[int, dict[str, Any]] = {}
    for leaf in leaves:
        path = leaf["path"]
        if len(path) == 3 and path[0] == 5 and isinstance(path[1], int) and path[1] in DIALOG_TARGET_IDS and path[2] == DIALOG_LANGUAGE_ID:
            if path[1] in target_entries:
                raise PatcherError(f"Dialog ID {path[1]} 有重複日文資源。")
            target_entries[path[1]] = leaf
    missing = sorted(DIALOG_REQUIRED_IDS - set(target_entries))
    if missing:
        raise PatcherError(f"缺少必要的設定／姓名 Dialog 資源：{missing}")
    planned = []
    unresolved_all = []
    changed_strings = 0
    found_ids = sorted(target_entries)
    for resource_id in found_ids:
        leaf = target_entries[resource_id]
        start, size = leaf["offset"], leaf["size"]
        original = pe.data[start:start + size]
        translated, changed, unresolved = rewrite_dialog_template(original, resource_id)
        if unresolved:
            unresolved_all.extend((resource_id, x) for x in unresolved)
        if translated != original:
            planned.append({"resource_id": resource_id, "data_entry": leaf["data_entry"],
                            "old_rva": leaf["rva"], "old_size": size,
                            "template": translated, "changed_strings": changed})
            changed_strings += changed
    if unresolved_all:
        sample = "; ".join(f"ID {rid}: {text[:32]}" for rid, text in unresolved_all[:8])
        raise PatcherError("目標 Dialog 尚有未翻譯的日文文字，拒絕輸出：" + sample)
    if not planned:
        return [], {"found_ids": found_ids, "rewritten_dialogs": 0,
                    "translated_strings": 0, "already_translated": True}
    return planned, {"found_ids": found_ids, "rewritten_dialogs": len(planned),
                     "translated_strings": changed_strings, "already_translated": False}


def _patch_dialog_resources(data: bytes, plan: list[dict[str, Any]]) -> tuple[bytes, dict[str, Any]]:
    if not plan:
        return data, {"rewritten_dialogs": 0, "resource_growth": 0}
    pe = PEImage.parse(data)
    rsrc = pe.section_by_name(".rsrc")
    raw_start, raw_size = rsrc.raw_offset, rsrc.raw_size
    if raw_start + raw_size != len(data):
        raise PatcherError(".rsrc 不是檔案最後一個區段，拒絕擴充以避免覆蓋其他資料。")
    # Appending is safe only when no other section follows in virtual address space.
    for sec in pe.sections:
        if sec.name == ".rsrc":
            continue
        if sec.virtual_address >= rsrc.virtual_address + max(rsrc.virtual_size, rsrc.raw_size):
            raise PatcherError("有其他 PE 區段位於 .rsrc 之後，拒絕擴充。")

    opt = pe.optional_offset
    file_alignment = _u32(data, opt + 36)
    section_alignment = _u32(data, opt + 32)
    if not file_alignment or file_alignment & (file_alignment - 1):
        raise PatcherError("PE FileAlignment 無效。")
    if not section_alignment or section_alignment & (section_alignment - 1):
        raise PatcherError("PE SectionAlignment 無效。")

    result = bytearray(data)
    appended = bytearray()
    for item in sorted(plan, key=lambda x: x["resource_id"]):
        aligned = _align(len(appended), 4)
        appended.extend(b"\0" * (aligned - len(appended)))
        relative = raw_size + len(appended)
        new_rva = rsrc.virtual_address + relative
        struct.pack_into("<II", result, item["data_entry"], new_rva, len(item["template"]))
        appended.extend(item["template"])

    new_virtual_size = raw_size + len(appended)
    new_raw_size = _align(new_virtual_size, file_alignment)
    old_raw_size = raw_size
    result.extend(appended)
    result.extend(b"\0" * (new_raw_size - new_virtual_size))

    section_header = rsrc.raw_offset  # not a header; locate exact header below
    for i, sec in enumerate(pe.sections):
        if sec.name == ".rsrc":
            section_header = pe.section_table_offset + i * 40
            break
    struct.pack_into("<I", result, section_header + 8, new_virtual_size)
    struct.pack_into("<I", result, section_header + 16, new_raw_size)
    # SizeOfInitializedData (offset +8 in PE32 Optional Header).
    initialized = _u32(data, opt + 8)
    struct.pack_into("<I", result, opt + 8, initialized + (new_raw_size - old_raw_size))
    # Resource data-directory size (index 2).
    dd = opt + (112 if pe.is_pe32_plus else 96)
    struct.pack_into("<I", result, dd + 20, new_virtual_size)
    max_end = max(
        (new_virtual_size if sec.name == ".rsrc" else max(sec.virtual_size, sec.raw_size))
        + sec.virtual_address
        for sec in pe.sections
    )
    struct.pack_into("<I", result, opt + 56, _align(max_end, section_alignment))
    return bytes(result), {"rewritten_dialogs": len(plan), "resource_growth": len(result) - len(data),
                           "new_resource_virtual_size": new_virtual_size}


def analyze_bytes(data: bytes, source_name: str = "<memory>") -> dict[str, Any]:
    pe = PEImage.parse(data)
    resolver = _find_codepage_resolver(pe)
    font = _locate_font_charset(pe)
    table = _locate_twb_table(pe)
    token_state, token_offset = _locate_name_token_group(data)

    planned: list[dict[str, Any]] = []
    if font["value"] == 0x80:
        planned.append({"offset": font["offset"], "old": b"\x80", "new": b"\x86",
                        "description": "字型字元集 SHIFTJIS 0x80 → GB2312 0x86", "kind": "core"})
    for old, new in PUNCTUATION_MAP.items():
        offset, state = table["entries"][old]
        if state == "old":
            planned.append({"offset": offset, "old": old + b"\0\0", "new": new + b"\0\0",
                            "description": f"TWB 標點 {old.hex(' ').upper()} → {new.hex(' ').upper()}", "kind": "core"})
    if token_state == "old":
        for i, (old, new) in enumerate(zip(NAME_TOKEN_OLD, NAME_TOKEN_NEW)):
            planned.append({"offset": token_offset + i * 8, "old": old, "new": new,
                            "description": f"動態人名標記 {i + 1}/5（包含自訂姓名標記）", "kind": "name_token"})

    dynamic, dynamic_report = _dynamic_prompt_plan(pe)
    planned.extend(dynamic)
    dialogs, dialog_report = _dialog_plan(pe)
    planned.sort(key=lambda x: x["offset"] if "offset" in x else x["data_entry"])
    for left, right in zip([x for x in planned if "offset" in x], [x for x in planned if "offset" in x][1:]):
        if left["offset"] + len(left["old"]) > right["offset"]:
            raise PatcherError("候選位元組修補區間重疊。")

    # Dialog edits are appended separately, but the resolver's bytes are protected.
    protected_start = resolver["target_offset"]
    protected_end = protected_start + resolver["length"]
    for item in planned:
        if "offset" in item and item["offset"] < protected_end and item["offset"] + len(item["old"]) > protected_start:
            raise PatcherError("候選修改與 ACP/OEMCP 解析函式重疊。")

    patch_bytes_count = sum(sum(a != b for a, b in zip(p["old"], p["new"])) for p in planned)
    status = "needs_patch" if planned or dialogs else "already_gbk"
    return {
        "tool": APP_NAME, "version": APP_VERSION, "source": source_name,
        "file_size": len(data), "sha256": sha256_bytes(data),
        "engine": {"identified": True, "architecture": "PE32 x86",
                   "image_base": f"0x{pe.image_base:X}", "sections": [asdict(x) for x in pe.sections]},
        "codepage_resolver": {"found": True, "call_rva": f"0x{resolver['call_rva']:X}",
                              "function_rva": f"0x{resolver['target_rva']:X}",
                              "sha256": resolver["sha256"], "modified": False},
        "font_charset": {"current": f"0x{font['value']:02X}", "target": "0x86",
                         "charset_rva": f"0x{font['charset_rva']:X}"},
        "twb_punctuation_table": {"marker_offset": f"0x{table['marker']:X}",
                                  "mapped_entries": len(PUNCTUATION_MAP)},
        "dynamic_name_tokens": {"state": token_state, "group_offset": f"0x{token_offset:X}",
                                "token_count": 5, "custom_name_token": "$beta"},
        "dynamic_prompts": dynamic_report,
        "dialog_resources": dialog_report,
        "status": status, "planned_byte_ranges": len(planned),
        "planned_changed_bytes": patch_bytes_count,
        "scope_notice": "保留 ACP/OEMCP 解析函式；修正字型、TWB 標點、動態姓名標記、已知設定流程 CP932 字串，以及指定 Dialog 資源。",
        "_byte_patches": planned,
        "_dialog_patches": dialogs,
    }


def _apply_byte_patches(data: bytes, items: list[dict[str, Any]]) -> bytes:
    out = bytearray(data)
    prepared = sorted((x for x in items if "offset" in x), key=lambda x: x["offset"])
    for item in prepared:
        p, old, new = item["offset"], item["old"], item["new"]
        if out[p:p + len(old)] != old:
            raise PatcherError(f"原始位元組驗證失敗：0x{p:X}。")
        if len(old) != len(new):
            raise PatcherError(f"修補長度不一致：{item['description']}")
        out[p:p + len(old)] = new
    return bytes(out)


def _public_report(report: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in report.items() if not k.startswith("_")}


def patch_bytes(data: bytes, source_name: str = "<memory>") -> tuple[bytes, dict[str, Any]]:
    report = analyze_bytes(data, source_name)
    if report["status"] == "already_gbk":
        raise PatcherError("此 EXE 已完成本工具支援的 GBK 修補。")
    resolver_before = _find_codepage_resolver(PEImage.parse(data))
    out = _apply_byte_patches(data, report["_byte_patches"])
    out, dialog_growth = _patch_dialog_resources(out, report["_dialog_patches"])
    # Verify no further supported modifications remain and the resolver is byte-identical.
    after = analyze_bytes(out, source_name)
    if after["status"] != "already_gbk":
        raise PatcherError("修補後驗證失敗：仍有未完成的 GBK／Dialog 修改。")
    start = resolver_before["target_offset"]
    end = start + resolver_before["length"]
    if data[start:end] != out[start:end]:
        raise PatcherError("安全驗證失敗：ACP/OEMCP 解析函式遭到修改。")
    public = _public_report(report)
    public["output_size"] = len(out)
    public["output_sha256"] = sha256_bytes(out)
    public["resolver_unchanged"] = True
    public["dialog_resource_growth"] = dialog_growth["resource_growth"]
    public["post_patch_status"] = after["status"]
    public["post_patch_dialog_resources"] = _public_report(after)["dialog_resources"]
    return out, public


def analyze_file(path: Path | str) -> dict[str, Any]:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise PatcherError(f"找不到 EXE：{source}")
    return _public_report(analyze_bytes(source.read_bytes(), str(source)))


def patch_file(source_path: Path | str, output_path: Path | str | None = None) -> tuple[Path, dict[str, Any]]:
    source = Path(source_path).expanduser().resolve()
    if not source.is_file():
        raise PatcherError(f"找不到來源 EXE：{source}")
    output = Path(output_path).expanduser().resolve() if output_path else source.with_name(source.stem + "_GBK.exe")
    if source == output:
        raise PatcherError("輸出路徑不可與來源 EXE 相同。")
    if output.exists():
        raise PatcherError(f"輸出檔已存在，拒絕覆蓋：{output}")
    result, report = patch_bytes(source.read_bytes(), str(source))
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
        output.unlink(missing_ok=True)
        raise
    report["output"] = str(output)
    return output, report


def _write_json(report: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Tmr-Hiro ADV System GBK／設定視窗修補器")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("inspect", help="分析引擎、動態姓名標記與 Dialog 資源")
    check.add_argument("input", type=Path)
    check.add_argument("--json", type=Path, default=None)
    patch = sub.add_parser("patch", help="另存 GBK EXE")
    patch.add_argument("input", type=Path)
    patch.add_argument("output", type=Path, nargs="?", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        fn = getattr(stream, "reconfigure", None)
        if callable(fn):
            try:
                fn(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    args = build_parser().parse_args(argv)
    try:
        if args.command == "inspect":
            report = analyze_bytes(args.input.read_bytes(), str(args.input))
            public = _public_report(report)
            if args.json:
                _write_json(public, args.json.expanduser().resolve())
            print(json.dumps(public, ensure_ascii=False, indent=2))
            return 0
        output, report = patch_file(args.input, args.output)
        print(f"[PASS] 已輸出：{output}")
        print(f"[INFO] 動態人名標記：5 個；引擎 UI 字串：{report['dynamic_prompts']['matched_text_kinds']}/{report['dynamic_prompts']['total_text_kinds']} 種")
        print(f"[INFO] Dialog：翻譯 {report['dialog_resources']['translated_strings']} 個字串")
        print(f"[INFO] ACP/OEMCP 解析函式保持原樣；輸出大小：{report['output_size']}")
        return 0
    except (PatcherError, OSError, ValueError, struct.error) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
