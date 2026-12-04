# 文件索引

本資料夾保存格式規格、測試計畫、參考專案檢視及各版本修正紀錄。**目前操作方式與功能限制以 Repository 根目錄的 `README.md` 為準；目前自動測試範圍以 `TEST_PLAN.md` 為準。**

## 現行維護文件

| 文件 | 說明 |
|---|---|
| [`FORMAT_NOTES.md`](FORMAT_NOTES.md) | PAC、SRP、VAR 格式結構、opcode、Festival SRP 變體、TXT 標頭、PAC 儲存層及獨立 BIN 匯出規則 |
| [`SRP_OPCODE_GUIDE.md`](SRP_OPCODE_GUIDE.md) | Type／Flags 完整 opcode 分類、已確認用途與後續分析利用方式 |
| [`SRP_FORMAT_OBSERVATIONS_1.0.6.md`](SRP_FORMAT_OBSERVATIONS_1.0.6.md) | **1.0.5 與 1.0.6 實測整合版**：Type 80 存檔格文字、Type 16 Effect ASCII／重複控制標記、Type 32 疑似貼圖指令、事件上下文、`_system.var.txt` 及 NP 座標測試；明確區分已實測與待確認內容 |
| [`SRP_RUBY_AND_IMAGE_ANIMATION_OBSERVATIONS.md`](SRP_RUBY_AND_IMAGE_ANIMATION_OBSERVATIONS.md) | **2026-12-04 新增觀察**：Type 0 文字中的 `<數字/讀音>` Ruby 標記候選，以及 Type 32／Flags 501（`0x01F50020`）圖片旋轉進場相關序列；列出原始 bytes、推測與待驗證項目，不代表已修改解析器 |
| [`SRP_OPTION_AND_STANDING_ASSET_OBSERVATIONS.md`](SRP_OPTION_AND_STANDING_ASSET_OBSERVATIONS.md) | **2026-12-04 新增觀察**：Type 16／Flags 20（`0x00140010`）選項格式、3-byte 控制前綴、`select_01`／`select_02` 標籤候選，以及 `stand_2344`、Type 32／Flags 203 相關立繪／圖片參數；區分參考解析器支持與待實機驗證推測 |
| [`SYSTEM_VAR_COORDINATE_VARIANTS.md`](SYSTEM_VAR_COORDINATE_VARIANTS.md) | 另一版遊戲 `_system.var.txt` 的 `NP_DRAW_POS_X=50`、`NP_DRAW_POS_Y=150` 樣本；與既有座標觀察分開記錄，不推定跨版本共用座標系統 |
| [`TEST_PLAN.md`](TEST_PLAN.md) | Actions #72 的 30 項 C# 自動測試、Festival SRP／BIN 樣本、獨立 BIN → TXT 回歸範圍、手動實機清單及驗證限制 |
| [`REFERENCE_REVIEW.md`](REFERENCE_REVIEW.md) | 主要參考專案的程式碼檢視與獨立實作決策 |
| [`REFERENCE_REVIEW_SRP_UPDATE_1.0.4.md`](REFERENCE_REVIEW_SRP_UPDATE_1.0.4.md) | SRP opcode、PAC nibble swap 及來源比對補充 |
| [`ENCODING_AND_SRP_FIXES_1.0.3.md`](ENCODING_AND_SRP_FIXES_1.0.3.md) | 1.0.3 編碼策略與後續修正背景；現行規則以 `FORMAT_NOTES.md` 為準 |
| [`SRP_BIN_VARIANT_00_00.md`](SRP_BIN_VARIANT_00_00.md) | `00_00.bin` 日文／簡中受控 SRP-like 變體、PAC Extract／Pack、獨立 BIN → TXT 的適用範圍與限制 |

第三方參考來源、參考範圍及授權狀態集中記錄於 Repository 根目錄的 [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)。

## 版本修正紀錄

以下文件保留當時的問題、修正內容與背景，**屬歷史紀錄，不代表目前程式仍採用該版本的實作方式**：

- [`FIXES_1.0.1.md`](FIXES_1.0.1.md) — 1.0.1 WPF 執行緒、路徑記憶及資料夾選擇器修正。
- [`REPAIR_NOTES_1.0.1.md`](REPAIR_NOTES_1.0.1.md) — 1.0.1 舊 SRP／VAR 假設的修正背景。
- [`FIXES_1.0.2.md`](FIXES_1.0.2.md) — 編碼、PUA、批次輸出及早期回歸測試修正。
- [`ENCODING_AND_SRP_FIXES_1.0.3.md`](ENCODING_AND_SRP_FIXES_1.0.3.md) — 1.0.3 編碼策略與 1.0.4 後續修正。
- [`HOTFIX_1.0.3_01.md`](HOTFIX_1.0.3_01.md) — 1.0.3 Hotfix 的 nibble swap 雙重處理問題。
- [`SRP_OPCODE_FIX_1.0.4.md`](SRP_OPCODE_FIX_1.0.4.md) — 1.0.4 SRP opcode 分類與解析原則更新。

## 舊版上傳指引（僅供追溯）

以下文件只對應當時的覆蓋包、舊版檔案清單或舊測試流程。**不要用它們判斷目前版本需要哪些檔案，也不要依照其中已過時的測試數量或外部測試檔案需求操作。**

- [`UPLOAD_INSTRUCTIONS_1.0.2.md`](UPLOAD_INSTRUCTIONS_1.0.2.md)
- [`UPLOAD_INSTRUCTIONS_1.0.3.md`](UPLOAD_INSTRUCTIONS_1.0.3.md)
- [`UPLOAD_INSTRUCTIONS_HOTFIX_1.0.3_01.md`](UPLOAD_INSTRUCTIONS_HOTFIX_1.0.3_01.md)
- [`UPLOAD_INSTRUCTIONS_SRP_OPCODE_FIX.md`](UPLOAD_INSTRUCTIONS_SRP_OPCODE_FIX.md)

目前的 GitHub 網頁版維護及 Actions 取件流程請見 Repository 根目錄的 [`UPLOAD_INSTRUCTIONS.md`](../UPLOAD_INSTRUCTIONS.md)。
