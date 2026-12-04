# GitHub 網頁版維護與建置流程

本文件是長期維護指引，不綁定某次 ZIP 的固定檔案數量。每次更新前，先確認檔案相對路徑、目前 `main` 內容及 Actions 結果；不要用舊版覆蓋包的檔案清單判斷目前 Repository 結構。

## 一、更新文件或程式

1. 開啟 [Tmr-Hiro-ADV-System](https://github.com/love80312/Tmr-Hiro-ADV-System)，確認分支為 `main`。
2. 將更新包解壓縮，依 ZIP 內的相對路徑進入對應資料夾。
3. 進入 Repository 對應目錄，使用 **Add file → Upload files** 上傳；同名檔案覆蓋，不存在的檔案新增。
4. 若 ZIP 包含同路徑的完整檔案，應直接覆蓋完整檔案，不要手動拼接程式碼片段。
5. 上傳前檢查檔案清單與 GitHub 顯示的差異，確認沒有把最外層包裝資料夾額外建立成 Repository 子目錄。
6. 在 Commit changes 中寫明修改範圍，提交至 `main`。

**刪除檔案：** 在 GitHub 網頁打開該檔案，點擊編輯按鈕旁的刪除檔案功能，確認路徑正確後提交。刪除前先確認沒有程式、Workflow、文件索引或測試引用。多份文件可分批刪除，避免一次提交難以追蹤。

## 二、主程式建置與回歸測試

`.github/workflows/build.yml` 的 `Build TmrHiroStudio` 會在 `main`／`master` 的 push、pull request 及手動觸發時執行：

1. 還原 WPF 主程式與 C# 測試專案。
2. 建置 Release x64 主程式。
3. 建置回歸測試專案。
4. 執行 C# 回歸測試（目前 45 項；實際數量以 `docs/TEST_PLAN.md` 及最新 Actions log 為準）。
5. 全部成功後建立 `TmrHiroStudio-Win10-x64` 免安裝資料夾並上傳 Artifact。

文件更新也會觸發主 Workflow。只要 Workflow 失敗，就不要把該次 Artifact 當成可用版本。成功後進入 Actions → 最新 `Build TmrHiroStudio` → Artifacts，下載 `TmrHiroStudio-Win10-x64`。Artifact 保留期限以該次執行頁面顯示為準。

## 三、Python 工具測試

三套 Python 工具的單元測試不屬於主程式 C# Workflow。從 Repository 根目錄執行：

```powershell
python -m unittest discover -s tools/ExePatch/tests -p "test_*.py" -v
python -m unittest discover -s tools/ExeTextLab/tests -p "test_*.py" -v
python -m unittest discover -s tools/TmrHiroGBK/tests -p "test_*.py" -v
```

TmrHiroGBK 另有手動觸發的 GitHub Actions，用 Repository 內六個 EXE 樣本進行辨識及修補驗證。該 Workflow 不代表 ExePatch 或 ExeTextLab 已納入相同流程。各工具的獨立測試方式請見 `docs/TEST_PLAN.md` 及各自 README。

## 四、測試與樣本維護規則

- 主程式 CI 直接使用 `test/00_00.bin`、`test/CN00_00.bin`、`test/90_06_Festival.bin`。
- TmrHiroGBK Repository 樣本驗證需要 `test/jp.exe`、`test/JP2.exe`、`test/JP098.exe`、`test/JP77.exe`、`test/CN.exe`、`test/gbk改壞無自訂人名.exe`。
- 完整 PAC、`test/testTXT/` 及 `留存/` 即使不屬於每次 CI 的必要輸入，也不可在未確認備份及用途前刪除。
- 更新文件中的測試項目或數量時，必須以測試程式的實際登記與成功 Actions log 核對，不以舊 README 數字推算。
- 修改 PAC／GRD／SRP／VAR Codec 後，除 CI 外仍應使用遊戲副本進行完整解包、未修改回封及實機載入測試。

## 五、免安裝程式內容

目前主 Workflow 將主程式 EXE、必要設定檔（若有）、`cp932-pua-map.tsv`、`README.md`、`LICENSE` 及 `THIRD_PARTY_NOTICES.md` 放入 `TmrHiroStudio-Win10-x64` Artifact。請保留同資料夾內的必要檔案，不要只單獨取出 EXE 使用。

## 六、最新成功紀錄

文件更新時記錄的最近成功基準：

- [Build TmrHiroStudio #47340714921](https://github.com/love80312/Tmr-Hiro-ADV-System/actions/runs/47340714921)
- Commit：`2b0ba81a54cc7ffc538b5e06b53d4353b540676f`
- 結果：主程式及測試專案建置成功、45 項 C# 測試通過、免安裝 Artifact 上傳成功。

後續請以最新提交對應的 Actions 結果取代此紀錄，並同步更新 `docs/TEST_PLAN.md`。
