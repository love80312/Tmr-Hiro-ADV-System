# GitHub 網頁版維護與建置流程（1.0.6）

本文件適用於透過 GitHub 網頁介面維護 `love80312/Tmr-Hiro-ADV-System` 的流程。舊版一次性修正包的指引只保留作為歷史紀錄；目前檔案清單與測試範圍以本文件及 `docs/TEST_PLAN.md` 為準。

## 本次文件更新包

本次 ZIP 僅更新以下 7 份 Markdown 文件，不包含程式碼、測試程式、Actions Workflow 或 `test/` 樣本：

```text
README.md
UPLOAD_INSTRUCTIONS.md
docs/README.md
docs/TEST_PLAN.md
docs/FORMAT_NOTES.md
docs/SRP_BIN_VARIANT_00_00.md
docs/SYSTEM_VAR_COORDINATE_VARIANTS.md
```

請解壓縮後，依照 ZIP 內的相對路徑，在 GitHub `main` 分支覆蓋同名文件；`docs/SYSTEM_VAR_COORDINATE_VARIANTS.md` 是新增檔案。不要把 ZIP 最外層資料夾名稱當成 Repository 子資料夾。不要刪除或覆蓋其他歷史文件。

## 透過 GitHub 網頁上傳

1. 開啟 Repository 的 `main` 分支。
2. 進入要更新的目錄（根目錄或 `docs/`）。
3. 使用 Add file → Upload files，選取對應的 Markdown 檔案；若使用網頁編輯器，請以完整檔案內容覆蓋。
4. 確認新增的 `docs/SYSTEM_VAR_COORDINATE_VARIANTS.md` 位於 `docs/`，不是 Repository 根目錄。
5. 確認差異中只有上述 7 份文件，再提交到 `main`。

## Actions 建置與測試

`.github/workflows/build.yml` 會在 `main`／`master` 的 push 及 pull request 觸發，也可手動執行。文件更新提交到 `main` 後，`Build TmrHiroStudio` 會照常執行完整流程：

1. 還原 WPF 主程式與測試專案。
2. 建置 Release x64 主程式。
3. 建置回歸測試專案。
4. 執行 C# 格式回歸測試；目前共 30 項。
5. 建立 `TmrHiroStudio-Win10-x64` 免安裝資料夾並上傳 Artifact。

只有前述建置與測試成功，才會執行 Artifact 上傳。Artifact 保留 30 天，請在期限內下載保存。文件更新不會修改程式功能，但 Actions 仍會重新建置及執行測試。

## 最近一次已驗證執行

- [Actions Run #72](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47172571533)
- Commit：`4ea499d2174d8d29de703e99dd22371b4ec3cbf7`
- 結果：主程式及測試專案建置成功、30 項 C# 回歸測試全部通過、免安裝 Artifact 上傳成功。
- Artifact：`TmrHiroStudio-Win10-x64`。

這是本次文件更新前的最近成功基準。後續提交仍應以該次提交所觸發的 Actions 結果為準，不要把 Run #72 的成功視為文件更新提交已通過。

## 下載免安裝程式

1. 開啟 Repository 的 **Actions**。
2. 選擇最新成功的 **Build TmrHiroStudio** 執行紀錄。
3. 在頁面下方的 Artifacts 區塊下載 `TmrHiroStudio-Win10-x64`。
4. 解壓縮後執行 `TmrHiroStudio.exe`。請保留同資料夾內的 `cp932-pua-map.tsv`、`TmrHiroStudio.exe.config`（若有）、`LICENSE`、`README.md` 及 `THIRD_PARTY_NOTICES.md`。

## 測試範圍提醒

30 項自動測試涵蓋 SRP／VAR 格式、編碼、未知 bytes 保留、PAC 層 nibble swap、Festival、`00_00.bin` 日文／簡中受控變體，以及獨立 BIN → TXT 的日文、簡中、Festival、無效檔案拒收和 GUI 檔案篩選規則。

自動測試不取代完整 PAC／GRD 封包檢查及遊戲實機測試。獨立 BIN 匯出預期輸入為 PAC 儲存態 SRP 候選；已解包 `.srp` 應使用一般 SRP 流程，不要改名成 `.bin` 再送入直接 BIN 路徑。詳細項目及手動清單請見 [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md)。
