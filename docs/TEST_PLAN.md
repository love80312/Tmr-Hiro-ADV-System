# 自動與手動回歸測試計畫

本文件區分主程式 C# CI、三套 Python 工具單元測試、TmrHiroGBK Repository 六樣本修補回歸，以及需要人工執行的遊戲實測。**不同測試流程不可合併計數。**

## 1. 主程式 C# CI

GitHub Actions Workflow：`Build TmrHiroStudio`（`.github/workflows/build.yml`）。在 `main`／`master` 的 push、pull request 及手動觸發時執行。流程依序還原主程式與測試專案、建置 Release x64、執行 C# 回歸測試，最後才建立並上傳免安裝 Artifact。

### 最近成功基準（2026-12-04）

- Workflow：Build TmrHiroStudio
- Run：[#47359214870](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359214870)
- Commit：`e8729cbb4dd05a0321f13dc8d890a9b7585dd2b7`
- 日期：2026-12-04
- 結果：主程式及測試專案建置成功、45 項 C# 回歸測試全部通過。

較早的測試入口整理基準為 [#47348229754](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47348229754)，本文件以最新成功 Run 作為目前基準。若後續新增或移除案例，應同步更新本表與最新 CI Run。

### C# 自動測試總數：45 項

| 測試組 | 數量 | 登記位置 |
|---|---:|---|
| SRP／VAR 基本格式、編碼及相容性 | 23 | `tests/TmrHiroStudio.Tests/Program.cs` |
| `00_00.bin` 日文／簡中受控變體 | 2 | `Srp00BinVariantTests.cs` |
| 獨立 PAC 儲存態 BIN → TXT | 5 | `StandalonePacStoredSrpBinTests.cs` |
| SRP TXT 註解、ASCII 識別碼及編碼錯誤診斷 | 8 | `SrpTextAnnotationTests.cs` |
| 批次輸出暫存、提交及回滾保護 | 7 | `BatchOutputStagerTests.cs` |
| **合計** | **45** | `TmrHiroStudio.Tests` |

**測試啟動方式：** 45 項全部由 `tests/TmrHiroStudio.Tests/Program.cs` 的 `Program.Main()` 明確啟動。`BatchOutputStagerTests.RunAll(Run)` 使用相同的 `Run` 計數器，因此 7 項批次輸出測試會納入最後的 `全部測試通過：45`。`BatchOutputStagerTests.cs` 不再宣告或依賴 `[ModuleInitializer]`。

### 主要測試範圍

**SRP／VAR 基本測試（23 項）**

1. SRP TXT v4 以 UTF-8 讀取後，依標頭 GBK 編碼正確回封。
2. VAR TXT v3 以 UTF-8 讀取。
3. 使用者提供的三組 GBK SRP Data 可正確解碼。
4. opcode `0x00150050` 訊息指令可辨識並往返。
5. opcode `0x00140010` 選項前綴與正文可往返。
6. Type 0 旁白依完整 opcode 規則辨識。
7. 未知 opcode 的原始 Data bytes 可保留。
8. 不含固定 footer 的有效 SRP 可解析。
9. 舊版 SRP TXT 資料夾掃描不要求固定 footer。
10. TXT 格式標頭掃描支援 UTF-8 BOM、UTF-16 LE BOM、UTF-16 BE BOM。
11. HeaderCount 與實際筆數不一致時，保留來源值與完整資料。
12. 新增或刪除指令後會更新 HeaderCount。
13. PAC 層 nibble swap 只處理 Data，且轉換可逆。
14. 真實 Festival SRP 樣本可辨識、解碼及 PAC 往返。
15. 截斷的 SRP 資料會拒絕解析。
16. GBK 無法解碼的 bytes 會以 `\xHH` 保留。
17. GBK／CP936 VAR 可往返。
18. CP932 VAR 可往返。
19. UTF-8 VAR 可往返。
20. RAW VAR 可往返。
21. 舊版 SRP TXT v3 可匯入。
22. 舊版 SRP TXT v3 的 Type 2／3 仍依舊格式保留二進位規則。
23. 舊版 VAR TXT v2 可匯入。

**00_00 受控變體（2 項）**

- `test/00_00.bin`：日文 CP932 變體辨識、Data-only nibble swap、TXT 往返，以及單筆 PAC Extract／Pack 逐 byte 相同。
- `test/CN00_00.bin`：簡中 CP936／GBK 變體辨識、Data-only nibble swap、TXT 往返，以及單筆 PAC Extract／Pack 逐 byte 相同。

**獨立 PAC 儲存態 BIN → TXT（5 項）**

- 日文 `00_00.bin`：直接 BIN 解碼、SRP TXT v4 匯出、UTF-8 無 BOM、未修改 TXT → SRP 逐 byte 還原。
- 簡中 `CN00_00.bin`：直接 BIN 解碼、預期編碼內容與 TXT 往返驗證。
- Festival `90_06_Festival.bin`：直接 BIN 解碼、GBK 訊息內容與 TXT 往返驗證。
- 無效、過短、截斷、缺少 SRP 簽章及不存在的 BIN 拒絕辨識。
- GUI 檔案選取規則：單檔及遞迴資料夾的 BIN 篩選；VAR-only 模式拒收 BIN。

**SRP 註解及編碼診斷（8 項）**

- Type 16／Flags 0 的純 ASCII 標籤明文化後逐 byte 回編。
- 非 ASCII／控制 bytes 維持十六進位表示。
- `TMRHIRO-NOTE` 註解匯入時忽略，不計入指令。
- 註解依完整 Type + Flags 判斷，未知 Data 不變。
- ASCII 標籤不參與 AUTO 編碼判斷。
- 註解精簡並緊鄰對應指令。
- VAR 編碼錯誤列出不同字元並去重。
- SRP 編碼錯誤列出不同字元並去重。

**BatchOutputStager（7 項）**

- 新輸出資料夾整批提交。
- 既有輸出資料夾寫入成功。
- 既有檔案衝突時整批不提交。
- 拒絕重複路徑與路徑穿越。
- 處理中失敗不留下半成品。
- 提交失敗可回滾且清除空目錄。
- 回滾失敗保留救援暫存。

### 獨立 BIN 測試限制

- 獨立 `.bin` 匯出不是通用 BIN 解碼器，只接受既有 SRP 完整結構辨識通過的受控候選。
- 直接 BIN 路徑預期來源是 **PAC 儲存態** 資料，匯出時會執行一次 Data nibble swap。已解包 `.srp` 應使用一般 SRP → TXT 流程，不要改名成 `.bin` 再輸入。
- `00_00.bin` 簽章只針對已驗證的日文 CP932 與簡中 CP936／GBK 樣本及其結構特徵，不代表所有 BIN 或所有遊戲變體均受支援。
- Festival 的直接 BIN 測試只使用 `test/90_06_Festival.bin` 樣本；不是對完整原始 PAC 執行全封包回封，也不是完整遊戲載入測試。
- 自動測試不代表已對整份 `test/cn.pac`、`test/jp.pac`、`test/cn2.pac` 進行逐筆掃描，也不代表 GRD PackType 1、`0xA1`、`0xA2` 所有變體都已由 CI 覆蓋。
- GUI 篩選測試覆蓋核心檔案篩選方法，不取代完整 WPF GUI 人工操作。

## 2. Python 工具獨立單元測試

GitHub Actions Workflow：`.github/workflows/python-tool-tests.yml`（`Python Tool Unit Tests`）。在 `main`／`master` 對三套工具程式、測試或指定測試樣本的 push／pull request 時執行，也可手動觸發。Workflow 使用 Python 3.14 x64，三套工具各自執行為獨立 job；其中一套失敗不會取消另外兩套測試。

| 工具 | 單元測試數 | 測試目錄 | 執行命令 |
|---|---:|---|---|
| ExePatch | 23 | `tools/ExePatch/tests` | `python -m unittest discover -s tools/ExePatch/tests -p "test_*.py" -v` |
| ExeTextLab | 24 | `tools/ExeTextLab/tests` | `python -m unittest discover -s tools/ExeTextLab/tests -p "test_*.py" -v` |
| TmrHiroGBK | 10 | `tools/TmrHiroGBK/tests` | `python -m unittest discover -s tools/TmrHiroGBK/tests -p "test_*.py" -v` |
| **合計** | **57** | 三個獨立 job | 不與 C# 測試混合計數 |

三套測試使用 Python 標準函式庫；ExePatch 的嚴格來源驗證依賴 Repository 樣本 `test/JP2.exe`，TmrHiroGBK 的樣本相關單元案例也會在該樣本存在時執行。Workflow 的 path filter 已納入相關測試樣本。

這個自動 Workflow 僅執行三套 Python 單元測試，不會產生修補後 EXE，也不會取代下節的六樣本回歸。

## 3. TmrHiroGBK Repository 六樣本手動回歸

GitHub Actions Workflow：`.github/workflows/TmrHiroGBK_ManualTest.yml`（`Tmr-Hiro GBK Patcher - 手動測試`），只使用 `workflow_dispatch` 手動觸發。它先執行 TmrHiroGBK 合成 PE 單元測試，再執行 `tools/TmrHiroGBK/validate_repository_samples.py`，使用 Repository 六個 EXE 樣本驗證版本辨識、修補輸出、姓名標記及錯誤樣本拒絕。

依賴樣本：

- `test/jp.exe`
- `test/JP2.exe`
- `test/JP098.exe`
- `test/JP77.exe`
- `test/CN.exe`
- `test/gbk改壞無自訂人名.exe`

該 Workflow 會在 GitHub Runner 暫存環境中產生五份 GBK 修補輸出，並對每份輸出執行逐 byte 二進位保留性稽核；遊戲 EXE 不會上傳或發布，Artifact 僅保留 `TmrHiro_GBK_Compatibility_Report.json`。這與三套 Python 單元測試 Workflow 的工作不同。

### 2026-12-04 0.2.0 CI 基準

- C# 主程式建置／45 項回歸：[Build #47359214870](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359214870)，PASS。
- Python 工具單元測試：[Python Tool Unit Tests #47359148686](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359148686)，ExePatch 23、ExeTextLab 24、TmrHiroGBK 10，合計 57 項 PASS。
- TmrHiroGBK 六樣本及二進位保留性：[Manual Test #47359313431](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359313431)，五款輸出逐 byte 稽核通過，錯誤固定 936 樣本安全拒絕；Artifact 僅含 JSON 報告。
- Python 工具發行包：[Package #47359214885](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47359214885)，四個必要檔案檢查及修補核心匯入成功。

六樣本動態設定字串辨識數：jp 67/68、JP2 68/68、JP098 62/68、JP77 62/68、CN 67/68。各版本差異須維持為版本特徵，不可為了達成 68/68 而對未知位址補寫。

Windows 10 實機啟動與遊戲內測試不由 GitHub Runner 自動完成，必須另外記錄實際測試的 EXE 版本及結果。

## 4. 手動回歸測試

### GUI

- [ ] 在 Windows 10 x64 啟動程式，確認視窗可正常顯示且沒有 XAML 載入錯誤。
- [ ] 將視窗縮小至可用最小尺寸附近，確認 PAC、GRD、SRP／VAR 頁籤內容可垂直捲動。
- [ ] 在三個頁籤檢查輸入欄、按鈕及提示文字沒有被裁切。
- [ ] 拖曳執行記錄區分隔線，確認記錄區可調整高度，且不遮住頁籤或狀態列。
- [ ] 確認工作執行時狀態、進度指示與執行記錄正常；工作結束後可繼續操作。

### BIN／PAC → SRP → TXT

- [x] 使用者已回報獨立 BIN → TXT 的 GUI 實際匯出成功。
- [x] 使用者已回報 PAC → SRP → TXT 的既有 GUI 流程實際成功。
- [ ] 以日文、簡中及 Festival 三份原始 PAC 儲存態 BIN 分別檢查 GUI 編碼選擇及輸出文字。
- [ ] 以不符合簽章的普通 BIN 測試單檔拒收與資料夾模式略過。
- [ ] 確認已由 PAC 解包的 `.srp` 仍走一般 SRP → TXT，不要改名成 `.bin` 再執行直接 BIN 路徑。

### PAC／SRP

- [ ] 使用日文版及簡體中文版 PAC 副本分別解包，確認資源數、檔名及 manifest 正常。
- [ ] 將原始資源未修改地回封，與來源封包比對並以遊戲副本測試。
- [ ] 使用含 Festival 資源的完整 PAC 副本解包，確認目標資源輸出為 `.srp`，而不是 `.bin`。
- [ ] 對完整 PAC 副本進行未修改回封，確認 PAC 索引、檔名、資源順序及檔案內容；再以遊戲副本確認可正常載入。
- [ ] 日文 SRP 使用 CP932；簡體中文 SRP 使用 GBK／CP936。不要只依 `jp`／`cn` 檔名推定每筆 Data 的編碼。
- [ ] 確認訊息 opcode `0x00150050`、旁白及選項 opcode `0x00140010` 可正確顯示。
- [ ] 確認選項前三個控制 bytes、跳轉標籤與未知 opcode Data 沒有遺失或被改寫。
- [ ] TXT → SRP 後重新匯出，比對 Type、Flags、Data、指令次序及 HeaderCount。
- [ ] 將重建 SRP／VAR 放回原解包資料夾，保留 `.tmrhiro.pac.json`，再回封至新的測試 PAC。
- [ ] 使用遊戲副本確認可啟動、讀取劇情、選項、場景切換及存檔／讀檔。

### VAR

- [ ] 依來源資料選擇 CP932、GBK／CP936、UTF-8 或 RAW。
- [ ] 確認 `[END]` 結尾、空字串及各筆長度欄位可正確往返。
- [ ] 比較不同遊戲版本的 `_system.var.txt`，保留 `NP_DRAW_POS_X/Y` 原始值；未確認座標系統前，不做統一換算或自動夾限。

### GRD

- [ ] 分別取樣 PackType 1、`0xA1`、`0xA2` 來源檔案進行 GRD → PNG，檢查影像尺寸、位置與 Alpha。
- [ ] 修改 PNG 像素時保留同名 `.grd.json`，再執行 PNG → GRD。
- [ ] 只將重建後的 `.grd` 複製回原 PAC 解包資料夾；不要將 PNG 或 `.grd.json` 留在 PAC 回封資料夾第一層。
- [ ] 確認回封後遊戲中的圖像顯示正常。原始 `0xA1`／`0xA2` 會以 PackType 1 RLE 重新壓縮，需特別實測目標遊戲是否接受。

### Tmr-Hiro GBK Patcher 0.2.0

以下是 Python GUI 與 GBK 輸出 EXE 的獨立人工驗收；CI 六樣本成功不代表已完成這些遊戲內步驟。

- [ ] Windows 10 x64 安裝包含 Tkinter 的 Python 3.10 以上版本。
- [ ] 解壓 Python 工具包，確認 GUI 與修補核心位於同一資料夾，雙擊 `TmrHiroGBK.pyw` 可正常啟動。
- [ ] 選擇 `JP2.exe`，分析狀態、動態設定字串數及 Dialog 辨識結果符合預期。
- [ ] 產生 `JP2_GBK.exe`，確認原始 EXE 未被覆蓋；已存在的輸出檔不會被覆蓋。
- [ ] 在遊戲副本中確認首次設定精靈、後續彈窗及設定文字正常顯示。
- [ ] 確認自訂姓氏、名字、暱稱、角色專屬稱呼欄位及動態人名標記正常。
- [ ] 確認一般對話及特殊標點顯示正常。
- [ ] 確認存檔、讀檔、重新啟動後姓名及設定仍正確。
- [ ] 若要宣稱 JP098／JP77 也已實機相容，須分別測試並記錄結果。

## 5. 測試樣本保留原則

測試資料用途及清單請見 Repository 根目錄 [`test/README.md`](../test/README.md)。主程式 C# CI 直接依賴 `00_00.bin`、`CN00_00.bin`、`90_06_Festival.bin`；ExePatch 與 TmrHiroGBK Python 測試依賴 `test/JP2.exe`；TmrHiroGBK 手動樣本驗證依賴六個 EXE。不要在未調整測試程式及重新驗證前刪除這些樣本。

`test/cn.pac`、`test/jp.pac`、`test/cn2.pac`、`test/testTXT/`、`留存/` 不應因未被 CI 直接讀取就判定為垃圾。它們是完整封包、TXT 對照或歷史留存資料；如需縮減 Repository，應先確認是否已有外部備份及其後續用途。

## 6. 已知尚待完成的驗證

- [ ] 對完整 `test/cn.pac`、`test/jp.pac` 執行逐筆資源及 opcode／編碼統計。
- [ ] 對完整原始 PAC 副本執行未修改回封與遊戲載入測試，包含實際 `spr.pac`。
- [ ] 以實際遊戲樣本確認不同版本的 GRD 壓縮類型相容性。
- [ ] 確認尚未辨識的 SRP opcode、特殊文字控制碼及私用造字資料。
- [ ] 取得已解包態 BIN 的可靠樣本與狀態辨識依據後，再評估是否擴充獨立 BIN 路徑；目前不可自行假設或自動切換 nibble 狀態。

自動測試通過只表示目前列出的程式回歸案例成功；未列入測試的遊戲變體及資源仍應保留原始備份並以副本驗證。
