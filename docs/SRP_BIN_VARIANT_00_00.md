# 00_00 BIN 變體：受控 SRP 辨識規則

## 狀態

- 支援範圍：針對 Repository 樣本 `test/00_00.bin`（日文 CP932）及 `test/CN00_00.bin`（簡體中文 CP936／GBK）所呈現的特定格式簽章。
- 證據：目前有兩份結構一致、文字編碼不同的真實樣本；這不代表已確認所有遊戲或所有 `.bin` 都使用相同格式。
- 目的：讓此類資源在 PAC 解包時被辨識為 `.srp`，並正確還原 PAC 儲存層的 nibble swap。
- 不處理：尚未辨識的 opcode 語意、資源參數翻譯及遊戲執行期效果。

## 已驗證樣本

| 項目 | `00_00.bin` | `CN00_00.bin` |
|---|---:|---:|
| 文字編碼 | CP932 | CP936／GBK |
| 檔案大小 | 1,053 bytes | 1,053 bytes |
| HeaderCount | 60 | 60 |
| 依 Length 解析的指令數 | 60 | 60 |
| 最後解析位置 | EOF（1,053） | EOF（1,053） |
| 尾端剩餘 bytes | 0 | 0 |

兩份檔案使用相同的 SRP 指令外框：UInt32 HeaderCount，接著重複的 UInt16 Length、UInt16 Type、UInt16 Flags 及 Data。Length 包含 Type、Flags 與 Data，不包含前方 Length 欄位。兩份樣本的 opcode 數量分布一致，主要差異在 Type 0／Flags 0 訊息與部分選項資料的字元編碼。

## 辨識簽章

### 快速前綴篩選

前 32 bytes 必須包含以下兩筆完整記錄：

1. Type 80／Flags 0／Data 長度 0。
2. Type 80／Flags 200／Data 長度 16。

這個條件只用於讓 PAC 解包器讀取完整候選資源，不足以單獨認定 SRP。

### 完整驗證

完整檔案必須通過全部指令 Length 與 EOF 邊界解析，並具有前三筆固定結構：

1. Type 80／Flags 0／空 Data。
2. Type 80／Flags 200／16-byte Data。
3. Type 80／Flags 201／1-byte Data。

此外，必須在「原始 PAC 儲存態 Data nibble swap 還原後」或「已解包態 Data」中同時找到：

- 至少 3 筆 Type 16／Flags 0，其 Data 是 ASCII 識別名稱（英數字、底線或連字號）。
- 至少 3 筆 Type 16／Flags 2，其 Data 以 `01 02` 開頭，後段是 ASCII 識別名稱。
- 至少 2 筆 Type 0／Flags 0，其 Data 可用 **CP932 或 CP936／GBK** 嚴格解碼，且重新編碼後逐 byte 完全一致。
- 至少 1 筆 Type 32／Flags 0，其 Data 前 2 bytes 後方為 ASCII 識別名稱。

文字編碼條件是 CP932 與 CP936 擇一通過，不要求兩者同時通過。這可接受已驗證的日文與簡體中文樣本，但仍保留前三筆結構、完整 EOF、識別標籤數量及 HeaderCount 等其他限制。

只有完整條件全數成立，才會接受為此受控變體。缺少任何一項就拒絕辨識，不對該 BIN 執行 nibble swap。

## PAC 儲存層轉換

此變體與既有 SRP 一樣，只對每筆指令的 Data 執行 nibble swap：

- 轉換 Data 內每一個 byte 的高低 4 bits。
- 不轉換 HeaderCount。
- 不轉換 Length、Type、Flags。
- 不調整資料長度、指令數或指令順序。

同一個轉換函式可用於解包與回封；nibble swap 本身是可逆操作。TXT 未修改的往返驗收必須比對原始 PAC 儲存態資源 bytes，而不只比對解析結果。

## 已確認的文字內容

日文樣本 `00_00.bin` 在 nibble swap 還原後，兩筆 Type 0／Flags 0 訊息可用 CP932 嚴格解碼：

- `【あずさルート分岐の選択肢までスキップしますか？】`
- `【あずさルート】が開放されました。初めからプレイしてみてください。`

簡體中文樣本 `CN00_00.bin` 的對應訊息可用 CP936／GBK 嚴格解碼並逐 byte 往返；CP932 嚴格解碼條件不成立。這就是舊辨識器誤拒絕 CN 樣本的原因。

部分 Type 16／Flags 0、Type 16／Flags 2 及 Type 32／Flags 0 Data 在轉換後呈現 ASCII 識別字串，但其 opcode 欄位語意尚未完整逆向。現階段仍應以原始二進位跳脫形式保留，不擅自把未確認的控制欄位轉成可編輯文字。

## 安全限制

- 不將所有 `.bin` 預設視為 SRP。
- 不放寬標準 SRP 或 Festival SRP 的既有簽章。
- 快速前綴只負責候選篩選；必須再通過完整結構與資料特徵驗證。
- 截斷、越界、簽章不完整或特徵不足的候選必須保留為 `.bin`／拒絕轉換。
- 未知 Type／Flags 的 Data 不解碼、不丟棄、不重排。
- 不以目前兩份樣本推論其他遊戲的通用規則。

## 回歸驗收

`00_00.bin` 變體測試應驗證：

1. 日文與簡體中文兩份樣本都能完整解析至 EOF，各為 60 筆指令。
2. 快速前綴能通過，但完整驗證才決定是否接受。
3. nibble swap 只改 Data；所有 Type、Flags、Length 與 Data 長度不變。
4. 日文樣本使用 CP932 正確解碼，簡體中文樣本使用 CP936／GBK 正確解碼。
5. 未修改 TXT → SRP → PAC 儲存態逐 byte 還原。
6. 單筆 PAC Extract 將兩份資源都輸出為 `.srp` 而不是 `.bin`。
7. PAC Extract → 未修改 TXT 編譯 → PAC Pack 後，測試 PAC 逐 byte 完全一致。
8. 缺少資源標籤簽章、HeaderCount 不符或截斷的假候選必須遭拒絕。
9. 標準 SRP、Festival SRP 及既有回歸測試維持原有結果。

此測試通過只代表這兩份真實樣本與受控簽章的回歸案例通過；仍需其他獨立遊戲樣本及實際遊戲載入測試，才可考慮擴大辨識規則。


## 受控辨識的額外限制

此變體要求 `HeaderCount` 必須與依 Length 完整解析到 EOF 的指令筆數相同。目前兩份樣本皆為 60／60。若未來另一份同族資源的 HeaderCount 不一致，現階段會保守輸出為 BIN，不會自動套用 nibble swap；取得更多樣本後再評估是否放寬。
