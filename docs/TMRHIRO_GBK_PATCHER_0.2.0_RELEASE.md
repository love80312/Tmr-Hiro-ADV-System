# Tmr-Hiro GBK Patcher 0.2.0 發行驗收紀錄

- 日期：2026-12-04
- Repository：love80312/Tmr-Hiro-ADV-System
- 版本：0.2.0
- 目前狀態：**CI 驗證通過；正式穩定版標記待 Windows 10 遊戲實機驗收紀錄**

## 1. CI 驗收結果

| 項目 | Actions | 結果 |
|---|---|---|
| TmrHiroStudio 建置及 C# 回歸 | [#47359214870](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359214870) | PASS，45 項 |
| 三套 Python 單元測試 | [#47359148686](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359148686) | PASS，23 + 24 + 10 = 57 項 |
| TmrHiroGBK 六樣本及二進位保留性 | [#47359313431](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359313431) | PASS |
| Python 工具發行包 | [#47359214885](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359214885) | PASS |

## 2. 六樣本修補及二進位保留性

| 原始樣本 | 動態設定字串 | Dialog | 結果 |
|---|---:|---:|---|
| jp.exe | 67 / 68 | 20 | PASS |
| JP2.exe | 68 / 68 | 21 | PASS |
| JP098.exe | 62 / 68 | 21 | PASS |
| JP77.exe | 62 / 68 | 21 | PASS |
| CN.exe | 67 / 68 | 20 | PASS |
| gbk改壞無自訂人名.exe | 不符合辨識條件 | — | 安全拒絕 |

五款輸出均通過以下檢查：

- 原始檔長度範圍內，非明確白名單位元組逐 byte 相同。
- 五個姓名標記槽位辨識及轉換。
- 指定 Dialog 資源的 Resource Data Entry 新 RVA／大小正確。
- .rsrc 尾端新增資料與對齊 padding 完全符合預期。
- 允許更新的 PE 尺寸欄位符合預期。
- ACP／OEMCP 代碼頁解析函式保持不變。
- 修補後可再次分析為 already_gbk。

jp.exe 與 CN.exe 修補後輸出逐 byte 相同；兩份來源只有 11 個位元組差異，均已由明確列出的修補範圍正常化，未發現未解釋差異。

上述是 CI 二進位修改範圍驗證，不代表所有遊戲環境的載入與遊玩均已通過。

## 3. Python 工具發行包

正式工具 Artifact 由 .github/workflows/TmrHiroGBK_Package.yml 產生。內容限定四個必要檔案：

- TmrHiroGBK.pyw
- tmr_hiro_gbk_patcher.py
- README.md
- LICENSE.txt

GUI 與修補核心放在同一資料夾。使用 Python 標準函式庫與 Tkinter，不需第三方套件。不包含遊戲 EXE、樣本、測試程式或測試輸出。打包流程檢查檔案清單、禁止 EXE／PYC／PYO，並在發行目錄執行核心模組匯入測試。

## 4. 測試產物與發行產物分流

| Workflow | 用途 | Artifact |
|---|---|---|
| Python Tool Unit Tests | 三套工具單元測試 | 無遊戲輸出 |
| Tmr-Hiro GBK Patcher - 手動測試 | 六樣本修補與二進位保留性稽核 | 僅 JSON 相容性報告 |
| Tmr-Hiro GBK Patcher - Python 工具打包 | 驗證及打包 GUI 工具 | 純 Python 工具包 |

手動回歸期間雖會在 GitHub Runner 暫存空間產生五份 GBK EXE，但不會將它們上傳到 Artifact，也不會當成工具發行內容。

## 5. Windows 10 實機驗收紀錄

CI 使用的 Windows Runner 不能取代使用者實際 Windows 10 遊戲環境。請在遊戲副本中記錄以下項目：

| 樣本 | GUI 啟動與分析 | 輸出 EXE 啟動 | 設定／彈窗 | 自訂姓名 | 對話／動態人名 | 存檔／讀檔 |
|---|---|---|---|---|---|---|
| JP2 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 |
| JP098 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 |
| JP77 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 |
| jp／CN 共用輸出 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 | 待實機紀錄 |

jp_GBK.exe 與 CN_GBK.exe 目前逐 byte 相同，實機測試先測其中一款即可。

## 6. 穩定版標記條件

完成以下項目後，才將 0.2.0 標記為正式穩定版並建立 v0.2.0 tag：

- [ ] Windows 10 x64 上雙擊 TmrHiroGBK.pyw，GUI 正常啟動。
- [ ] JP2.exe 分析與 GBK 輸出成功，來源 EXE 未被覆蓋。
- [ ] 至少一款 GBK 輸出 EXE 能正常進入遊戲。
- [ ] 首次設定視窗、後續彈窗及自訂姓名視窗文字正常。
- [ ] 動態姓名標記及一般對話顯示正常。
- [ ] 存檔、讀檔及重新啟動後姓名／設定正常。
- [ ] 若宣稱支援 JP098／JP77，須另外記錄其實機結果；CI 樣本通過不自動視為遊戲版本相容性實測。

在上述項目尚未有實際結果前，正式狀態應保持「CI 驗證通過的 0.2.0 候選版」，不應以 CI PASS 代替實機測試聲明。
