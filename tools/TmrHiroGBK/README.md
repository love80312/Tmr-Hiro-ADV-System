# Tmr-Hiro GBK Patcher 0.1.0

Tmr-Hiro ADV System 專用 GBK 引擎修補器。這不是通用 Windows EXE 修補器，也不是文字翻譯／替換工具。工具以引擎內部特徵自動定位修改位置，不使用 JP、JP2、JP098 或 JP77 的固定檔案偏移。

## 0.1.0 修改範圍

只修改兩類已由 Repository 樣本交叉確認的引擎設定：

1. **字型字元集**：定位 `GDI32!CreateFontA` 的已知參數排列，將 `lfCharSet` 從 `0x80`（SHIFTJIS_CHARSET）改為 `0x86`（GB2312_CHARSET）。
2. **TWB 標點表**：定位唯一的 `TWB_AUTO`／`TWB_CLOSE` 常數表，將以下五組 CP932 位元組改為對應 GBK 位元組：

| 原 CP932 | GBK | 用途 |
|---|---|---|
| `81 40` | `A1 A1` | 全形空格 |
| `81 69` | `A3 A8` | 全形左括號 |
| `81 75` | `A1 B8` | 左雙引號 |
| `81 6A` | `A3 A9` | 全形右括號 |
| `81 76` | `A1 B9` | 右雙引號 |

每筆修改都必須先符合預期原始位元組，且只替換相同長度。輸出 EXE 的檔案大小不變。

## 明確不修改的項目

- 不修改 `GetACP`／`GetOEMCP` 語系與代碼頁解析函式。
- 不將代碼頁強制固定成 936。
- 不修改遊戲對話、劇情、SRP／PAC 資料、人名、自訂名稱或特殊標記。
- 不修改 Dialog、StringTable、Version Resource 或其他 PE 資源。
- 不搬移 PE 區段、不重建資源、不改變 Entry Point。

保留 ACP／OEMCP 解析函式是本工具的安全要求。先前的 `gbk改壞無自訂人名.exe` 將原始 `CALL` 改成固定 `MOV EAX, 936`，本工具會因引擎指紋不符而拒絕該檔案。

## 支援範圍

0.1.0 以 Repository 內四款日文原版 EXE 為目標：

- `test/jp.exe`
- `test/JP2.exe`
- `test/JP098.exe`
- `test/JP77.exe`

另以 `test/CN.exe` 作為已修補參照，要求工具辨識為 `already_gbk`；以 `test/gbk改壞無自訂人名.exe` 作為錯誤修改反例，要求安全拒絕。

本版本只接受符合已確認的 PE32 x86 引擎特徵的 EXE。未命中、命中不唯一、表格異常、原始參數值不符或 ACP／OEMCP 函式形狀不同時，一律停止，不猜測、不嘗試其他位址。

## GUI 使用方式

1. Windows 安裝版 Python 需包含 Tkinter。
2. 雙擊 `TmrHiroGBK.pyw`。
3. 選擇遊戲原版 EXE。
4. 按「分析 EXE」確認引擎辨識與預計修改項目。
5. 按「製作 GBK 版 EXE」。工具會另存 `*_GBK.exe`，不覆蓋來源檔案。

## 命令列

分析 EXE：

```powershell
python tmr_hiro_gbk_patcher.py inspect "game.exe"
```

分析並輸出 JSON：

```powershell
python tmr_hiro_gbk_patcher.py inspect "game.exe" --json "game_gbk_check.json"
```

製作 GBK 版（自動輸出 `game_GBK.exe`）：

```powershell
python tmr_hiro_gbk_patcher.py patch "game.exe"
```

指定輸出位置：

```powershell
python tmr_hiro_gbk_patcher.py patch "game.exe" "game_GBK.exe"
```

## 修補後驗證

修補前後會檢查：

- PE32 x86 與引擎共通程式碼指紋。
- `CreateFontA` 呼叫與字元集參數排列。
- `TWB_AUTO`／`TWB_CLOSE` 表格位置、槽位和五組標點值。
- ACP／OEMCP 解析函式中的 `GetACP`／`GetOEMCP` 參照及 CP932 對應流程。
- 輸出可再次辨識為 `already_gbk`。
- 原始 ACP／OEMCP 函式 0x90 bytes 的 SHA-256 與原始位元組完全一致。
- 檔案大小與原始 EXE 相同。

工具不覆蓋來源 EXE，也不覆蓋已存在的輸出檔。已經完成本版本修改的 EXE 會被辨識為 `already_gbk`，拒絕重複套用。

## 測試

合成 PE 單元測試：

```powershell
python -m unittest discover -s tests -v
```

Repository 六樣本回歸測試由 `.github/workflows/TmrHiroGBK_ManualTest.yml` 手動觸發。測試會：

- 對 jp、JP2、JP098、JP77 四款日文原版產生 GBK 版。
- 驗證每款只改變 11 個位元組、大小不變、解析函式保持原樣。
- 驗證 `jp.exe` 修補結果與既有 `CN.exe` 完全逐位元組相同。
- 驗證 `CN.exe` 不會被重複修補。
- 驗證固定 936 的錯誤樣本會被拒絕。
- 上傳四款 GBK 版 EXE 與 JSON 報告 Artifact。

## 實際遊戲測試提醒

自動測試只能確認 EXE 符合已知引擎特徵、修改內容精確且保留其他程式碼；它不能取代每款遊戲的實機測試。請先備份原版，將輸出 EXE 放在測試副本中，確認遊戲啟動、設定視窗、一般對話、人名／自訂人名、標點及存檔流程正常後，再考慮替換正式檔案。

本工具不會把日文資源自動轉成 GBK。遊戲中的文字資料仍需由相應的資源處理流程提供正確編碼。
