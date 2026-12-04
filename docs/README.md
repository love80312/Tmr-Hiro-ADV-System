# 文件索引

本資料夾保存 TmrHiroStudio 的格式實作依據、SRP 研究紀錄、測試計畫及歷史修正紀錄。**目前實際功能與操作限制以 Repository 根目錄 `README.md` 為準；自動測試範圍以本文件連結的 `TEST_PLAN.md` 為準。**

## 現行實作與維護文件

| 文件 | 定位 |
|---|---|
| [`FORMAT_NOTES.md`](FORMAT_NOTES.md) | PAC、GRD、SRP、VAR 的現行格式實作筆記；與程式行為不一致時，先檢查程式及測試，再更新本文。 |
| [`SRP_OPCODE_GUIDE.md`](SRP_OPCODE_GUIDE.md) | Type／Flags 完整 opcode 分類；區分程式已採用的判斷條件與尚待驗證的語意。 |
| [`OPCODE_ANNOTATIONS.md`](OPCODE_ANNOTATIONS.md) | TXT `TMRHIRO-NOTE` 註解、ASCII 識別碼及明文辨識的規則。 |
| [`SRP_BIN_VARIANT_00_00.md`](SRP_BIN_VARIANT_00_00.md) | `00_00.bin` 日文／簡中受控變體、PAC 儲存層及獨立 BIN → TXT 的適用範圍。 |
| [`TEST_PLAN.md`](TEST_PLAN.md) | 主程式 C# CI、Python 工具獨立測試、真實樣本依賴及手動實機測試清單。 |
| [`REFERENCE_REVIEW.md`](REFERENCE_REVIEW.md) | 參考專案的程式碼檢視、來源範圍及獨立實作決策。 |
| [`REFERENCE_REVIEW_SRP_UPDATE_1.0.4.md`](REFERENCE_REVIEW_SRP_UPDATE_1.0.4.md) | SRP opcode、PAC nibble swap 及參考來源比對的補充紀錄。 |

## 格式研究與實測觀察

下列文件是樣本研究紀錄，不應直接視為所有遊戲版本通用的正式格式規格。每份文件內的「已確認」、「候選」及「待驗證」狀態必須保留；未經測試的猜測不可直接變成解析器規則。

| 文件 | 研究範圍 |
|---|---|
| [`SRP_FORMAT_OBSERVATIONS_1.0.6.md`](SRP_FORMAT_OBSERVATIONS_1.0.6.md) | Type 80 存檔格文字、Type 16 Effect／控制標記、Type 32 貼圖候選、事件上下文及 `_system.var.txt` 觀察。 |
| [`SRP_OPTION_AND_STANDING_ASSET_OBSERVATIONS.md`](SRP_OPTION_AND_STANDING_ASSET_OBSERVATIONS.md) | 選項指令、3-byte 控制前綴、分支標籤候選、立繪識別字串及圖片參數。 |
| [`SRP_RUBY_AND_IMAGE_ANIMATION_OBSERVATIONS.md`](SRP_RUBY_AND_IMAGE_ANIMATION_OBSERVATIONS.md) | Type 0 Ruby 標記候選、圖片旋轉進場相關指令序列及其待驗證假設。 |
| [`SYSTEM_VAR_COORDINATE_VARIANTS.md`](SYSTEM_VAR_COORDINATE_VARIANTS.md) | 另一版遊戲 `_system.var.txt` 的 `NP_DRAW_POS_X=50`、`NP_DRAW_POS_Y=150` 樣本；不推定跨版本使用相同座標系統。 |

## 歷史修正紀錄

以下文件保留當時問題、修正背景及版本演進，**不是目前操作指引，也不代表主程式仍採用舊版實作**。如與目前程式行為衝突，應以現行程式碼、回歸測試及 `FORMAT_NOTES.md` 為準。

- [`FIXES_1.0.1.md`](FIXES_1.0.1.md) — WPF 執行緒、路徑記憶及資料夾選擇器修正。
- [`REPAIR_NOTES_1.0.1.md`](REPAIR_NOTES_1.0.1.md) — 舊 SRP／VAR 假設的修正背景。
- [`FIXES_1.0.2.md`](FIXES_1.0.2.md) — 編碼、PUA、批次輸出及早期回歸測試修正。
- [`ENCODING_AND_SRP_FIXES_1.0.3.md`](ENCODING_AND_SRP_FIXES_1.0.3.md) — 1.0.3 編碼策略及 1.0.4 後續修正背景。
- [`HOTFIX_1.0.3_01.md`](HOTFIX_1.0.3_01.md) — nibble swap 雙重處理問題及 Hotfix 背景。
- [`SRP_OPCODE_FIX_1.0.4.md`](SRP_OPCODE_FIX_1.0.4.md) — 完整 opcode 分類、SRP 解析及回封原則更新。

## 其他專案文件

- Repository 根目錄 [`README.md`](../README.md)：主程式功能及操作入口。
- Repository 根目錄 [`UPLOAD_INSTRUCTIONS.md`](../UPLOAD_INSTRUCTIONS.md)：GitHub 網頁版維護、檔案更新及 Actions 驗證流程。
- Repository 根目錄 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)：第三方參考來源與授權狀態。
- [`../tools/ExePatch/README.md`](../tools/ExePatch/README.md)：JP2 專用 EXE 修補器。
- [`../tools/ExeTextLab/README.md`](../tools/ExeTextLab/README.md)：PE 文字與資源分析工具。
- [`../tools/TmrHiroGBK/README.md`](../tools/TmrHiroGBK/README.md)：Tmr-Hiro GBK 相容性修補器。
- [`../test/README.md`](../test/README.md)：Repository 內遊戲樣本的用途及保留原則。
