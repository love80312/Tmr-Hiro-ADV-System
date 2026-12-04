# Tmr-Hiro GBK Patcher 0.2.0

Tmr-Hiro ADV System 專用 GBK 相容性修補器。這不是通用 Windows EXE 轉碼器，也不會翻譯遊戲劇本或 PAC／SRP 資料。修補位置由引擎指紋、連續標記群組、PE Resource Directory 與 CP932 字串內容定位；不使用 JP／JP2／JP098／JP77 的固定檔案偏移。

## 0.2.0 修正範圍

### 引擎編碼相容性

1. 定位 GDI32!CreateFontA 參數，將 lfCharSet 從 0x80（SHIFTJIS_CHARSET）改為 0x86（GB2312_CHARSET）。
2. 定位 TWB_AUTO／TWB_CLOSE 標點表，將五組 CP932 標點位元組轉為 GBK。
3. 定位完整的五個連續動態姓名標記槽位，將 $α～$ε 的 CP932 標記轉為對應 GBK 位元組。其中 $β 是自訂人名標記。
4. 在 .data 區段以 CP932 原字串及 NUL 結尾辨識設定精靈的動態文字，轉為 GBK。共收錄 68 種文字：27 種顯示設定精靈提示與類型名稱、15 種解析度／DirectX 錯誤與設定狀態、另外 26 種程式啟動／結束、遊戲光碟、作業系統資訊、DirectX 初始化／裝置錯誤及支援資訊。短字串若同時是較長錯誤訊息的尾段，會排除重疊區間，避免重複修補。不同遊戲版本可能缺少部分精靈提示，報告會列出版本差異，不以固定位置補寫。

### 設定視窗與自訂姓名視窗

解析 PE Resource Directory，依資源類型、Dialog ID 及日文語系 1041 定位視窗範本，保留 Dialog／控制項 ID、樣式、座標、字型設定及事件識別碼，只翻譯可見文字。

涵蓋的 Dialog ID：

- 自訂姓名：103、104、132、133、134
- 主角招牌台詞：115
- 顯示設定流程：116、118～131、135（135 在較舊的 jp.exe 中不存在，屬可選項）

自訂姓名視窗包含姓名標題、確定、預設值、姓、名、暱稱，以及角色專屬稱呼欄位。設定流程 Dialog 的 UTF-16 LE 字串仍以 UTF-16 LE 寫回；執行期 .data 動態字串則使用 GBK，兩者不混用。

Dialog 範本可能因翻譯長度而增長。工具會將新範本附加至 .rsrc 區段末端，更新 Resource Data Entry、.rsrc 區段尺寸、資源目錄尺寸、SizeOfInitializedData 及 SizeOfImage。因此 0.2.0 輸出 EXE 的檔案大小可能增加；這是資源擴充，不是遊戲程式碼被重定位。

## 明確保護項目

- 不修改 GetACP／GetOEMCP 代碼頁解析函式。
- 不把代碼頁解析強制改成 MOV EAX, 936。
- 不修改遊戲對話、劇情、SRP／PAC、存檔內容或其他遊戲專屬資料。
- 不修改 Dialog 以外的 PE 資源。
- 不搬移 .text／.rdata／.data 區段，不更動 Entry Point。
- 不覆蓋來源 EXE 或已存在的輸出 EXE。

若 PE 結構、標記群組、Dialog 資源或原始位元組驗證不符合已知特徵，工具會停止，不猜測位置。

## 支援樣本與回歸測試

Repository 內使用下列 EXE 樣本做自動回歸，這些樣本不會放進 Python 工具發行包：

- test/jp.exe
- test/JP2.exe
- test/JP098.exe
- test/JP77.exe
- test/CN.exe（既有部分 GBK 修改的延續修補樣本）
- test/gbk改壞無自訂人名.exe（固定 936 的錯誤修改反例，必須拒絕）

## Python 工具發行包

正式工具 Artifact 與 Repository 回歸測試產物分開。TmrHiro-GBK-Patcher-0.2.0-Python-Tool 只包含以下四個檔案：

    TmrHiro-GBK-Patcher-0.2.0/
    ├─ TmrHiroGBK.pyw
    ├─ tmr_hiro_gbk_patcher.py
    ├─ README.md
    └─ LICENSE.txt

不包含遊戲 EXE、Repository 測試樣本、測試輸出或測試程式。工具依賴 Python 標準函式庫及 Tkinter，不需要安裝第三方 Python 套件。Windows 使用者請安裝包含 Tcl/Tk 的 Python 3.10 以上版本。

GitHub Actions Artifact 會直接封裝上述資料夾，下載後只需解壓一次，不會再在 Artifact ZIP 裡面多包一層 ZIP。

## GUI 使用方式

1. 解壓 Python 工具發行包，保持 TmrHiroGBK.pyw 與 tmr_hiro_gbk_patcher.py 位於同一資料夾。
2. 雙擊 TmrHiroGBK.pyw。
3. 選擇 Tmr-Hiro ADV System 的原版 EXE。
4. 按「分析 EXE」，確認引擎、姓名標記、動態設定文字及 Dialog 偵測結果。
5. 按「製作 GBK 版 EXE」。工具會另存 *_GBK.exe，不會覆蓋來源檔。

## 命令列

分析 EXE：

```powershell
python tmr_hiro_gbk_patcher.py inspect "game.exe"
```

輸出分析報告：

```powershell
python tmr_hiro_gbk_patcher.py inspect "game.exe" --json "game_gbk_check.json"
```

製作 GBK 版：

```powershell
python tmr_hiro_gbk_patcher.py patch "game.exe"
```

指定輸出檔：

```powershell
python tmr_hiro_gbk_patcher.py patch "game.exe" "game_GBK.exe"
```

## 二進位保留性稽核

Repository 的 validate_repository_samples.py 會在每個樣本修補後，將輸出與來源 EXE 進行逐 byte 比對。此稽核不只檢查 ACP／OEMCP 函式，而是檢查整份來源檔案：

- 原始檔長度範圍內，只有分析報告列出的等長位元組修補範圍可以改變。
- Dialog Resource Data Entry 只允許更新對應資源的 RVA 與大小，並逐筆驗證新指標。
- PE 只允許更新 .rsrc 的 VirtualSize／SizeOfRawData、SizeOfInitializedData、Resource Data Directory Size 及 SizeOfImage；每個欄位都會驗證預期值。
- 原始檔尾端新增的資料，必須精確等於已翻譯 Dialog 範本、4-byte 對齊空隙及 FileAlignment padding；不允許混入其他資料。
- 原始檔中所有不屬於上述白名單的位元組必須完全相同。只要偵測到一個非目標位元組變更，整個樣本回歸就會失敗。

jp.exe 與 CN.exe 的來源 Git Blob SHA-1 不同，但目前產生的 GBK 輸出 SHA-256 相同。回歸程式會進一步逐 byte 比較兩份來源與輸出，確認來源差異是否全部由各自明確列出的修補範圍正常化；若存在未被修補解釋的差異，會直接失敗，不會只憑相同雜湊就視為正常。

這項檢查是對「工具修改範圍」的二進位保留性證明；它不等於已驗證遊戲能在所有 Windows 環境正常執行，仍需實際遊戲測試。

## 驗證項目

修補前後會檢查：

- PE32 x86 與 Tmr-Hiro 代碼頁解析函式指紋。
- CreateFontA 字型字元集與 TWB_AUTO 標點表。
- 五個動態姓名標記是否整組轉換。
- 68 種設定精靈 CP932 字串的辨識、GBK 編碼容量及版本差異。
- 姓名／設定 Dialog ID 是否存在、文字是否完成翻譯、Resource Data Entry 是否正確重定向。
- 新輸出能否重新分析為 already_gbk。
- ACP／OEMCP 解析函式 0x90 bytes 是否逐位元組保持不變。
- 輸出 EXE 原始長度範圍內，所有白名單以外的 bytes 是否逐 byte 相同。
- .rsrc 尾端新增內容及 PE 尺寸欄位是否完全符合預期。
- jp.exe／CN.exe 輸出相同時，兩份來源間的差異是否全部由修補正常化。

## 測試與產物分工

TmrHiroGBK 單元測試目前共 10 項；其中真實樣本測試會驗證 JP2 的二進位保留性，以及 jp.exe／CN.exe 相同輸出的正常化原因。

三套 Python 單元測試由 .github/workflows/python-tool-tests.yml 自動執行。六樣本完整回歸由 .github/workflows/TmrHiroGBK_ManualTest.yml 手動觸發。回歸期間會在 GitHub Runner 的暫存環境產生五份 GBK EXE 作為測試對象；這些 EXE 不會上傳或發布，手動測試 Workflow 只保留 TmrHiro_GBK_Compatibility_Report.json。

正式 Python 工具 Artifact 則由 .github/workflows/TmrHiroGBK_Package.yml 獨立產生，Artifact 名稱為 TmrHiro-GBK-Patcher-0.2.0-Python-Tool。這才是供使用者下載的工具包，內容只有 GUI、修補核心、README 與 LICENSE。

## 0.2.0 CI 驗收基準（2026-12-04）

| 驗收項目 | GitHub Actions | 結果 |
|---|---|---|
| C# 主程式建置／45 項回歸 | [Build #47359214870](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359214870) | PASS |
| 三套 Python 單元測試：23 + 24 + 10 = 57 項 | [Python Tests #47359148686](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359148686) | PASS |
| TmrHiroGBK 六樣本回歸與逐 byte 保留性稽核 | [Manual Test #47359313431](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359313431) | PASS |
| 純 Python 工具包建立與匯入驗證 | [Package #47359214885](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359214885) | PASS |

六樣本辨識結果：jp 67/68、JP2 68/68、JP098 62/68、JP77 62/68、CN 67/68。版本差異是目前樣本的實測特徵，不可為了補足 68/68 而對未知位址寫入資料。

正式穩定版標記仍應以 Windows 10 實機／遊戲內測試結果為準；CI 通過不等於已驗證所有遊戲版本的載入、存檔與遊玩。

## 實際遊戲測試

CI 可以驗證 PE 結構、資源重建、標記轉換及二進位修改範圍，但不能替代遊戲內測試。請在遊戲副本中檢查：

1. 首次啟動設定精靈及後續彈窗。
2. 自訂姓名視窗：姓、名、暱稱與角色專屬稱呼欄位。
3. 自訂姓名的輸入、預設值、存檔及重新載入。
4. 一般對話、人名標記及特殊標點。
5. 遊戲啟動、存檔與讀檔流程。

本工具只處理引擎相容性及指定系統視窗文字，不會將日文遊戲劇本或其他資源自動轉為 GBK。
