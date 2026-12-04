# GitHub 網頁版維護與建置流程

本文件是長期維護指引，不綁定某次 ZIP 的固定檔案數量。每次更新前，先確認檔案相對路徑、目前 `main` 內容及 Actions 結果；不要用舊版覆蓋包的檔案清單判斷目前 Repository 結構。

## 一、更新文件或程式

1. 開啟 [Tmr-Hiro-ADV-System](https://github.com/love80312/Tmr-Hiro-ADV-System)，確認分支為 `main`。
2. 將更新包解壓縮，依 ZIP 內的相對路徑進入對應資料夾。
3. 進入 Repository 對應目錄，使用 **Add file → Upload files** 上傳；同名檔案覆蓋，不存在的檔案新增。
4. ZIP 內含同路徑完整檔案時，直接覆蓋完整檔案，不要手動拼接程式碼片段。
5. 上傳前檢查檔案清單與 GitHub 顯示的差異，確認沒有把最外層包裝資料夾額外建立成 Repository 子目錄。
6. 在 Commit changes 中寫明修改範圍，提交至 `main`。

**刪除檔案：** 在 GitHub 網頁打開該檔案，使用刪除檔案功能，確認路徑正確後提交。刪除前先確認沒有程式、Workflow、文件索引或測試引用。

## 二、主程式 C# 建置與回歸測試

`.github/workflows/build.yml` 的 `Build TmrHiroStudio` 會在 `main`／`master` 的 push、pull request 及手動觸發時執行：

1. 還原 WPF 主程式與 C# 測試專案。
2. 建置 Release x64 主程式。
3. 建置回歸測試專案。
4. 執行 C# 回歸測試（目前 45 項；實際數量以 `docs/TEST_PLAN.md` 及最新 Actions log 為準）。
5. 測試成功後，Workflow 會依設定建立並上傳免安裝 Artifact。

C# 45 項測試由 `tests/TmrHiroStudio.Tests/Program.cs` 的 `Program.Main()` 明確啟動。`BatchOutputStagerTests.RunAll(Run)` 共 7 項會使用同一個計數器；不再使用 `ModuleInitializer`。

文件與程式更新都會觸發主 Workflow。只要 Workflow 失敗，就不要把該次執行產物視為已通過驗證。測試數量或測試啟動方式改變時，應同步更新 `docs/TEST_PLAN.md`。

## 三、三套 Python 工具自動單元測試

`.github/workflows/python-tool-tests.yml`（`Python Tool Unit Tests`）會在三套工具程式、測試、測試 Workflow 或 `test/JP2.exe` 有變更時，自動於 push／pull request 執行；也可從 Actions 手動觸發。

Workflow 使用 Python 3.14 x64，三套工具分成三個獨立 job：

| 工具 | 測試數 | 單獨執行命令 |
|---|---:|---|
| ExePatch | 23 | `python -m unittest discover -s tools/ExePatch/tests -p "test_*.py" -v` |
| ExeTextLab | 24 | `python -m unittest discover -s tools/ExeTextLab/tests -p "test_*.py" -v` |
| TmrHiroGBK | 9 | `python -m unittest discover -s tools/TmrHiroGBK/tests -p "test_*.py" -v` |

合計 56 項 Python 單元測試。這些測試與 C# 的 45 項分開計數；其中一套失敗不會取消另外兩套 job。

## 四、TmrHiroGBK 六樣本手動回歸

`.github/workflows/TmrHiroGBK_ManualTest.yml` 是原 `.github/workflows/TmrHiro_ExePatch_ManualTest.yml` 的正確命名版本。此 Workflow 使用 `workflow_dispatch` 手動觸發，除執行 TmrHiroGBK 單元測試外，還會驗證 Repository 六個 EXE 樣本，並製作五份 GBK 修補輸出與 JSON 相容性報告。

**更名時必須刪除舊檔：** `.github/workflows/TmrHiro_ExePatch_ManualTest.yml`。不要讓新舊兩份 Workflow 同時保留，以免在 Actions 中出現重複的手動測試入口。

該 Workflow 不代表 ExePatch 或 ExeTextLab 的 Repository 樣本回歸；三套 Python 單元測試統一由 `python-tool-tests.yml` 管理。

## 五、測試與樣本維護規則

- 主程式 C# CI 直接使用 `test/00_00.bin`、`test/CN00_00.bin`、`test/90_06_Festival.bin`。
- ExePatch 與 TmrHiroGBK 單元測試使用 `test/JP2.exe`；TmrHiroGBK 六樣本手動回歸還需要 `test/jp.exe`、`test/JP098.exe`、`test/JP77.exe`、`test/CN.exe`、`test/gbk改壞無自訂人名.exe`。
- 完整 PAC、`test/testTXT/` 及 `留存/` 即使不屬於每次 CI 的必要輸入，也不可在未確認備份及用途前刪除。
- 更新文件中的測試項目或數量時，必須以測試程式的實際登記與成功 Actions log 核對，不以舊 README 數字推算。
- 修改 PAC／GRD／SRP／VAR Codec 後，除 CI 外仍應使用遊戲副本進行完整解包、未修改回封及實機載入測試。

## 六、免安裝程式內容

主 Workflow 會將主程式 EXE、必要設定檔（若有）、`cp932-pua-map.tsv`、`README.md`、`LICENSE` 及 `THIRD_PARTY_NOTICES.md` 放入免安裝 Artifact。請保留同資料夾內的必要檔案，不要只單獨取出 EXE 使用。
