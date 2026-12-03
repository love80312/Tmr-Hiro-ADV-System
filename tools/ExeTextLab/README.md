# ExeTextLab 0.1.0

Windows PE 執行檔（EXE／DLL）文字與資源分析工具。使用 Python 標準函式庫，不需安裝第三方套件；GUI 版可直接雙擊 `ExeTextLab.pyw` 啟動。

## 目前功能

- 辨識 PE32／PE32+、x86／x64、Entry Point、ImageBase、Section 及 Resource Directory。
- 掃描非執行 Section 的 NUL 結尾字串，提供 ASCII、CP932、GBK、Big5 候選解碼；可自行加入 CP1252 或其他 Python 支援的編碼。
- 掃描 UTF-16LE／UTF-16BE 原始字串，並以較保守的文字特徵篩選。
- 解析 RT_DIALOG（一般及 Extended Dialog Template），列出標題、字型、控制項 ID、文字及座標。
- 解析 RT_STRING StringTable，還原字串 ID。
- 匯出 JSON 分析報告，包含 SHA-256、Git blob SHA-1、檔案偏移、原始位元組及解碼候選。
- 透過 JSON 修補設定執行「原位、等長」位元組替換。每筆必須符合原始位元組；支援文字依指定編碼轉換、NUL 結尾與零填充。
- 修補前檢查檔案大小／SHA-256、原始位元組、修補區間重疊及輸出路徑；不覆蓋來源 EXE 或既有輸出檔。

## GUI 使用方式

1. Windows 安裝版 Python 需包含 Tkinter。
2. 雙擊 `ExeTextLab.pyw`。
3. 選擇 EXE／DLL，按「開始分析」。
4. 以篩選欄搜尋文字，選取項目可查看原始位元組、偏移及詳細資料。
5. 「匯出分析報告 JSON」可儲存完整掃描結果。
6. 選取原始 ANSI／UTF-16 字串後，可「將選取字串加入修補」；再儲存修補設定，必要時載入設定並另存修改版 EXE。

資源解析的 Dialog／StringTable 項目目前提供閱讀與報告，不允許直接用一般原位修補功能修改。這些資源可能包含可變長度結構、資源 RVA 及目錄指標，必須由下一階段的資源重建功能處理。

## 命令列

分析並匯出 JSON：

```powershell
python exe_text_lab.py analyze "game.exe" --out "game_report.json"
```

掃描額外編碼及執行 Section：

```powershell
python exe_text_lab.py analyze "game.exe" --encodings "cp932,gbk,big5,cp1252" --include-code --out "game_report.json"
```

套用修補設定並另存新檔：

```powershell
python exe_text_lab.py patch "game.exe" "game_patch_profile.json" "game_patched.exe"
```

## 編碼判斷注意事項

同一段位元組可能同時能被 CP932、GBK 或 Big5 解碼。工具只列出候選，不會宣稱自動判定結果必然正確。應搭配文字內容、API 呼叫（例如 `MessageBoxA`、`SetWindowTextA`、`DialogBoxParamA`）、呼叫端使用方式與實際執行結果確認。

`.text` 預設不掃描，以降低機器碼誤判；勾選「也掃描可執行 .text Section」會增加結果數量與誤判。ANSI／Unicode 字串掃描亦使用啟發式篩選，仍可能漏掉短字串、非 NUL 結尾字串及壓縮／加密字串。

## 修補限制

0.1.0 只支援明確指定的原位等長修改。文字替換必須能以指定編碼無損編碼，且「文字＋終止符」不可超過原字串空間。較短內容會以指定填充位元組補齊；一般字串預設使用 `00`。不支援自動移動資料、更新指標、擴張 Section、資源重定位、重建 Dialog／Menu／Version 資源或修改程式碼邏輯。

因此，0.1.0 是通用分析器與受控修補核心，不是自動日文轉 GBK 工具。像 JP2 GBK 1.4.0 這種需要同步修改 Dialog、動態字串、程式碼常數及多種字串表的案例，仍應保留專用設定檔／專用修補器，不可直接把其他遊戲套用 JP2 的偏移。

## 測試

```powershell
python -m unittest discover -s tests -v
```

測試包含 PE 標頭、標準 Dialog、StringTable、CP932／GBK／UTF-16LE 掃描、修補設定、SHA-256 驗證、區間重疊檢查與禁止覆蓋。這些測試不等於所有第三方 EXE 都已完成實機驗證。
