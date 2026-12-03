# 自動與手動回歸測試（TmrHiroStudio 1.0.6）

## CI 自動測試

GitHub Actions 會依序還原主程式與測試專案、建置 Release x64、執行回歸測試，最後才建立並上傳免安裝 Artifact。任一建置或測試階段失敗，都不會執行成功的 Artifact 上傳步驟。

### 最近一次成功驗證

- Workflow：Build TmrHiroStudio
- Run：[#66](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47150497851)
- Commit：8f435c074fa24afbbbe6eaa588b208210f7ad3d0
- 觸發方式：push 至 main
- 結果：Release x64 主程式建置成功、測試專案建置成功、24 項 C# 回歸測試全部通過、免安裝 Artifact 上傳成功。
- C# 建置輸出：0 Warning、0 Error。
- Artifact：TmrHiroStudio-Win10-x64（由該次 Actions 執行產生）。

### 自動測試項目（24 項）

1. SRP TXT v4 以 UTF-8 讀取後，依標頭 GBK 編碼正確回封。
2. VAR TXT v3 以 UTF-8 讀取。
3. 使用者提供的三組 GBK SRP Data 可正確解碼。
4. opcode 0x00150050 訊息指令可辨識並往返。
5. opcode 0x00140010 選項前綴與正文可往返。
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
24. `00_00.bin` 受控變體辨識、Data-only nibble swap、CP932 解碼、TXT 往返及單筆 PAC Extract／Pack 逐 byte 相同。

### Festival SRP 自動測試範圍

測試使用 Repository 內的真實資源樣本 `test/90_06_Festival.bin`：

- 驗證 533 筆指令與 HeaderCount。
- 驗證第一筆 FES_START 起始標記。
- 驗證訊息 opcode、Festival 控制 opcode 與預期結尾記錄。
- 驗證 GBK 訊息文字「行动选择」可正確解碼。
- 驗證已解包 SRP → TXT → SRP 可逐位元組還原。
- 將真實樣本包進測試用的單筆 PAC V1 封包，實際執行 PAC Extract 與 Pack，確認辨識為 `.srp` 而不是 `.bin`，且測試封包回封後逐位元組一致。

**範圍限制：**目前測試的是從 `spr.pac` 取出的真實 Festival SRP 資源，以及由測試程式建立的單筆 PAC 包裝；不是對原始完整 `spr.pac` 執行全封包回封，也不是完整遊戲載入測試。

### 自動測試範圍限制

目前 24 項 C# 回歸測試主要驗證 SRP／VAR 文字容器、opcode 分類、位元組保留、編碼、PAC 層 nibble swap，以及 Festival 與 `00_00.bin` 樣本的單筆 PAC 往返。這不代表已自動完成整份 `test/cn.pac`、`test/jp.pac` 的逐筆掃描，也不代表 GRD PackType 1、`0xA1`、`0xA2` 的所有變體都已由 CI 覆蓋。完整 PAC／GRD 封包往返與遊戲載入仍需依下列手動清單驗證。

- `test/00_00.bin` 目前以單一樣本及嚴格簽章進行受控辨識；不代表所有 BIN 或其他遊戲變體均受支援。

## ExeTextLab Python 回歸測試（獨立執行）

此測試集不屬於 `Build TmrHiroStudio` 的 #66 C# Actions 工作流程，需在有 Python 3.10+ 的環境另行執行：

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

自動測試通過只表示目前列出的程式回歸案例成功；未列入測試的遊戲變體及資源仍應保留原始備份並以副本驗證。
