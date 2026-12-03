# 自動與手動回歸測試（TmrHiroStudio 1.0.6）

## CI 自動測試

GitHub Actions 會依序還原主程式與測試專案、建置 Release x64、執行 C# 回歸測試，最後才建立並上傳免安裝 Artifact。任一建置或測試階段失敗，都不會執行成功的 Artifact 上傳步驟。

### 最近一次成功驗證

- Workflow：Build TmrHiroStudio
- Run：[#72](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47172571533)
- Commit：`4ea499d2174d8d29de703e99dd22371b4ec3cbf7`
- 觸發方式：push 至 main
- 結果：Release x64 主程式建置成功、測試專案建置成功、30 項 C# 回歸測試全部通過、免安裝 Artifact 上傳成功。
- Job：Build, test and package Windows 10 x64
- Artifact：`TmrHiroStudio-Win10-x64`（由該次 Actions 執行產生，保留期限 30 天）。

### 自動測試項目（30 項）

以下項目對應 `tests/TmrHiroStudio.Tests/Program.cs` 及其呼叫的兩組測試類別。總數為 23 項一般測試、2 項 00_00 變體測試及 5 項獨立 BIN 測試。

**SRP／VAR 一般測試（23 項）**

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

**00_00.bin 受控變體測試（2 項）**

24. `00_00.bin` 日文 CP932 變體辨識、Data-only nibble swap、TXT 往返，以及單筆 PAC Extract／Pack 逐 byte 相同。
25. `CN00_00.bin` 簡中 CP936／GBK 變體辨識、Data-only nibble swap、TXT 往返，以及單筆 PAC Extract／Pack 逐 byte 相同。

**獨立 PAC 儲存態 BIN → TXT 測試（5 項）**

26. `00_00.bin` 日文 CP932：直接 BIN 解碼、SRP TXT v4 匯出、UTF-8 無 BOM、未修改 TXT → SRP 逐 byte 還原。
27. `CN00_00.bin` 簡中 GBK：直接 BIN 解碼、預期編碼內容與 TXT 往返驗證。
28. `90_06_Festival.bin` Festival 變體：直接 BIN 解碼、GBK 訊息內容與 TXT 往返驗證。
29. 無效、過短、截斷、缺少 SRP 簽章及不存在的 BIN 檔案拒絕辨識；解碼失敗時不回傳部分資料。
30. GUI 檔案選取規則：單檔 SRP 匯出與 SRP + VAR 匯出可接受有效 BIN；VAR-only 模式拒收 BIN；資料夾遞迴掃描只收錄符合條件的 BIN，並排除無效 BIN。

### 獨立 BIN 測試的實際驗證範圍

新增測試使用 Repository 內的真實樣本：

- `test/00_00.bin`：日文 CP932，60 筆指令。
- `test/CN00_00.bin`：簡體中文 CP936／GBK，60 筆指令。
- `test/90_06_Festival.bin`：Festival 變體，533 筆指令。

每份樣本都會驗證輸入通過受控辨識、還原結果符合 Data nibble swap、HeaderCount／Type／Flags／Data 長度及指令數保持不變、匯出 TXT 為 UTF-8 無 BOM，並以未修改 TXT 回編比對已解包 SRP bytes。GUI 篩選測試透過測試程式呼叫 `GetScriptBinaryFiles`，檢查單檔與遞迴資料夾的篩選規則；它不等於完整執行 WPF 視窗所有互動。

原有 Festival SRP 測試另外驗證 FES_START、必要 opcode、結尾記錄、GBK 訊息，以及測試用單筆 PAC 的 Extract／Pack 往返。

### 自動測試範圍限制

- 獨立 `.bin` 匯出不是通用 BIN 解碼器，只接受 `ScriptCodec.LooksLikePacSrp` 通過的受控 SRP 候選。
- 獨立 BIN 路徑預期來源是 **PAC 儲存態** 資料，匯出時會執行一次 Data nibble swap。辨識器目前不提供使用者選擇「已儲存態／已解包態」的狀態切換；已解包 `.srp` 應使用一般 SRP → TXT 流程，不要改名成 `.bin` 再輸入。
- `00_00.bin` 簽章只針對已驗證的日文 CP932 與簡中 CP936／GBK 樣本及其結構特徵，不代表所有 BIN 或所有遊戲變體均受支援。
- Festival 的直接 BIN 測試只使用 `test/90_06_Festival.bin` 樣本；不是對原始完整 `spr.pac` 執行全封包回封，也不是完整遊戲載入測試。
- 自動測試不代表已對整份 `test/cn.pac`、`test/jp.pac` 進行逐筆掃描，也不代表 GRD PackType 1、`0xA1`、`0xA2` 的所有變體都已由 CI 覆蓋。
- 測試專案中的檔案選取測試覆蓋核心篩選方法，不取代實際 WPF GUI 人工操作及不同遊戲版本的實機測試。

## ExeTextLab Python 回歸測試（獨立執行）

此測試集不屬於 `Build TmrHiroStudio` 的 #72 C# Actions 工作流程，需在有 Python 3.10+ 的環境另行執行：

```powershell
python -m unittest discover -s tools/ExeTextLab/tests -p "test_*.py" -v
```

測試涵蓋 PE32／PE32+ 標頭讀取、截斷及長度不足的 Optional Header 拒絕、資源／字串解析、文字候選掃描，以及修補設定的位元組驗證、輸出保護與往返。PE Optional Header 的錯誤輸入必須轉成 `ExeTextLabError`，不可讓 `struct.error` 洩漏到 GUI 回呼。

## 手動回歸測試

### GUI（1.0.6）

- [ ] 在 Windows 10 x64 啟動程式，確認視窗可正常顯示且沒有 XAML 載入錯誤。
- [ ] 將視窗縮小至可用最小尺寸附近，確認 PAC、GRD、SRP／VAR 頁籤內容可垂直捲動。
- [ ] 在 PAC、GRD、SRP／VAR 三個頁籤檢查輸入欄、按鈕及提示文字沒有被裁切。
- [ ] 拖曳執行記錄區上方分隔線，確認記錄區可調整高度，且不會遮住頁籤或狀態列。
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
- [ ] 使用實際含 Festival 資源的完整 `spr.pac` 副本解包，確認目標資源輸出為 `.srp`，而不是 `.bin`。
- [ ] 對完整 `spr.pac` 副本進行未修改回封，確認 PAC 索引、檔名、資源順序及檔案內容；再使用遊戲副本確認可正常載入。
- [ ] 日文 SRP 使用 CP932；簡體中文 SRP 使用 GBK／CP936。不要只依 `jp`／`cn` 檔名推定每筆 Data 的編碼。
- [ ] 確認訊息 opcode `0x00150050`、旁白及選項 opcode `0x00140010` 可正確顯示。
- [ ] 確認選項前三個控制 bytes、跳轉標籤與未知 opcode Data 沒有遺失或被改寫。
- [ ] TXT → SRP 後重新匯出，比對 Type、Flags、Data、指令次序及 HeaderCount。
- [ ] 將重建 SRP／VAR 放回原解包資料夾，保留 `.tmrhiro.pac.json`，再回封至新的測試 PAC。
- [ ] 使用遊戲副本確認可啟動、讀取劇情、選項、場景切換及存檔／讀檔。

### VAR

- [ ] 依來源資料選擇 CP932、GBK／CP936、UTF-8 或 RAW。
- [ ] 確認 `[END]` 結尾、空字串及各筆長度欄位可正確往返。
- [ ] 比較不同遊戲版本的 `_system.var.txt`，保留 `NP_DRAW_POS_X/Y` 原始值；未確認各版本座標系統前，不做統一換算或自動夾限。

### GRD

- [ ] 分別取樣 PackType 1、`0xA1`、`0xA2` 來源檔案進行 GRD → PNG，檢查影像尺寸、位置與 Alpha。
- [ ] 修改 PNG 像素時保留同名 `.grd.json`，再執行 PNG → GRD。
- [ ] 只將重建後的 `.grd` 複製回原 PAC 解包資料夾；不要將 PNG 或 `.grd.json` 留在 PAC 回封資料夾第一層。
- [ ] 確認回封後遊戲中的圖像顯示正常。原始 `0xA1`／`0xA2` 會以 PackType 1 RLE 重新壓縮，需特別實測目標遊戲是否接受。

## 已知尚待完成的驗證

- [ ] 對完整 `test/cn.pac`、`test/jp.pac` 執行逐筆資源及 opcode／編碼統計。
- [ ] 對完整原始 PAC 副本執行未修改回封與遊戲載入測試，包含實際 `spr.pac`。
- [ ] 以實際遊戲樣本確認不同版本的 GRD 壓縮類型相容性。
- [ ] 確認尚未辨識的 SRP opcode、特殊文字控制碼及私用造字資料。
- [ ] 取得已解包態 BIN 的可靠樣本與狀態辨識依據後，再評估是否擴充獨立 BIN 路徑；目前不可自行假設或自動切換 nibble 狀態。

自動測試通過只表示目前列出的程式回歸案例成功；未列入測試的遊戲變體及資源仍應保留原始備份並以副本驗證。
