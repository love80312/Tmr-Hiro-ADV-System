# JP2 日版 EXE → GBK／正體中文修改工具

版本：`1.2.0`

本工具只支援 Repository `test/JP2.exe` 中已確認的特定原始版本，不是通用 EXE 轉碼器。只使用 Python 標準函式庫，不需安裝第三方套件；GUI 需要 Windows 版 Python 內含 Tkinter。

## 檔案

- `JP2_GBK_Patch.pyw`：雙擊啟動的 Windows GUI。
- `patch_jp2_gbk.py`：修改核心，也可從命令列執行。
- `tests/test_patch_jp2_gbk.py`：單元測試。
- `.github/workflows/TmrHiro_ExePatch_ManualTest.yml`：手動測試 Workflow（位於 Repository 根目錄）。

## 使用方式

1. 雙擊 `JP2_GBK_Patch.pyw`。
2. 選擇 Repository `test/JP2.exe` 的原始檔。
3. 選擇輸出位置，預設檔名為 `JP2_GBK_TC.exe`。
4. 工具會檢查原始檔 SHA-1、PE 結構、指定修改位元組及設定視窗資源，再另存新檔。

輸出檔不可預先存在；原始 JP2.exe 不會被覆蓋。

命令列範例：

```powershell
python patch_jp2_gbk.py "test\JP2.exe" "test\JP2_GBK_TC.exe"
```

## 1.2.0 修改內容

### GBK 支援修正

沿用 1.1.0 已驗證的九處固定位元組修改：GDI 字型字元集、全形空白／引號對應，以及五個動態文字標記 `＄α～＄ε`。其中 `＄β` 是自訂人名標記。

保留 `0xADCDE` 原始字碼頁解析函式呼叫 `E8 95 01 00 00`，不改成固定 CP936。

### 設定視窗正體中文

將以下 15 個日文 Dialog 資源的介面字串翻譯為台灣正體中文：

`116、118、119、120、121、122、124、125、126、127、128、129、130、131、135`

內容涵蓋顯示設定、視窗解析度、圖片繪製／載入、縮圖、視窗縮放、全螢幕設定、設定完成確認、字型選擇及相關確認視窗。

**設定視窗文字保留原本的 UTF-16 LE，不轉成 GBK。** 修改時只重建 Dialog 文字欄位，保留資源語系、Dialog ID、控制項 ID、控制項類別、座標、尺寸、樣式、字型設定及事件所依賴的識別碼。新 Dialog 資料附加到 `.rsrc` 區段末端，並更新對應資源資料指標及 PE 區段尺寸。

### 安全限制

- 僅接受指定檔案大小、PE32 x86 結構及原始 Git blob SHA-1。
- 檢查既有九處固定修改位置，不接受已修改版本。
- 確認原始字碼頁解析函式保持不變。
- 只修改指定 15 個日文設定相關 Dialog 資源，不改動名稱輸入、遊戲劇本或其他資源。
- 輸出採獨占建立方式，不覆蓋既有檔案。

## 測試

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

單元測試包含位元組修正、安全檢查、Dialog UTF-16 LE 字串重建及控制項識別碼保留。GitHub Actions 手動測試會使用 Repository 的實際 `test/JP2.exe` 執行完整修改並上傳產物。單元測試或 Actions 通過不等於已在遊戲內實際驗證所有設定視窗；仍需在 GBK 模式下實機檢查首次啟動流程。

## 重要限制

EXE 仍使用部分 ANSI 版 Windows API。這次先修正 Dialog 資源內的文字，不改動 API 呼叫及整體字碼頁流程。若修改後仍有亂碼，應進一步追蹤 ANSI API 的資源字串轉換路徑，而不是把 UTF-16 資源硬轉為 GBK。
