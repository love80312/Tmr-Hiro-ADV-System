# JP2 日版 EXE → GBK／正體中文修改工具

版本：`1.4.0`

本工具只支援 Repository `test/JP2.exe` 中已確認的特定原始版本，不是通用 EXE 轉碼器。只使用 Python 標準函式庫，不需安裝第三方套件；GUI 需要 Windows 版 Python 內含 Tkinter。

## 檔案

- `JP2_GBK_Patch.pyw`：雙擊啟動的 Windows GUI。
- `patch_jp2_gbk.py`：修改核心，也可從命令列執行。
- `tests/test_patch_jp2_gbk.py`：單元測試。

## 使用方式

1. 雙擊 `JP2_GBK_Patch.pyw`。
2. 選擇 Repository `test/JP2.exe` 的原始檔。
3. 選擇輸出位置，預設檔名為 `JP2_GBK_TC.exe`。
4. 工具會檢查原始檔 SHA-1、PE 結構、指定修改位元組、動態提示字串及設定視窗資源，再另存新檔。

輸出檔不可預先存在；原始 JP2.exe 不會被覆蓋。

命令列範例：

```powershell
python patch_jp2_gbk.py "test\\JP2.exe" "test\\JP2_GBK_TC.exe"
```

## 1.4.0 修改內容

### GBK 支援修正

沿用 1.1.0 已驗證的九處固定位元組修改：GDI 字型字元集、全形空白／引號對應，以及五個動態文字標記 `＄α～＄ε`。其中 `＄β` 是自訂人名標記。

保留原始字碼頁解析函式，不改成固定 CP936。

### 顯示設定流程動態文字

工具辨識並轉換設定流程的執行期字串，依各遊戲版本的實際字串指紋處理；短字串與較長訊息有重疊時會排除重複修補。版本缺少部分字串時會回報差異，不以固定位置補寫。

### 設定視窗正體中文

解析 PE Resource Directory，依資源類型、Dialog ID 及日文語系定位視窗範本。重建時保留 Dialog／控制項 ID、樣式、座標、尺寸、字型設定及事件識別碼，只翻譯可見文字。必要的新範本資料附加至 `.rsrc` 區段末端並更新資源指標及 PE 區段尺寸。

Dialog 資源文字與執行期動態文字位於不同資料路徑，必須使用各自正確的編碼處理，不可混用。

## 安全限制

- 僅接受指定原始版本、PE 結構及原始檔指紋。
- 檢查固定修改位置與 CP932 原始字串，不接受已修改或不符合指紋的版本。
- 確認原始字碼頁解析函式保持不變。
- 只修改已指定的提示及 Dialog，不改動遊戲劇本、存檔或其他資源。
- 輸出採獨占建立方式，不覆蓋來源 EXE 或既有輸出。

## 測試

從 Repository 根目錄執行：

```powershell
python -m unittest discover -s tools/ExePatch/tests -p "test_*.py" -v
```

目前單元測試檔包含 23 項測試，涵蓋 PE 範圍／位元組修改、五個動態標記、設定流程提示、Dialog 資源、來源驗證及輸出保護。嚴格樣本測試使用 Repository 的 `test/JP2.exe`；若以未包含該樣本的獨立副本執行，真實樣本測試可能略過。

**重要：** `.github/workflows/TmrHiro_ExePatch_ManualTest.yml` 目前實際執行的是 TmrHiroGBK 工具，不是本 JP2 專用工具；不可將該 Workflow 當成 ExePatch 的 CI 驗證。ExePatch 目前以本 README 的獨立 Python 測試指令執行。

單元測試通過不等於已在遊戲內實際驗證。請使用遊戲副本檢查設定流程、自訂姓名、特殊標點、對話、存檔及讀檔。
