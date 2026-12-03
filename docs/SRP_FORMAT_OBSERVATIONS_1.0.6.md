# Tmr-Hiro SRP 新增實測與 TXT 表示規格（1.0.6 整合版）

- 更新日期：2026-12-03
- 適用專案：TmrHiroStudio 1.0.6
- 文件性質：既有 SRP 格式研究的補充整合；收錄先前 1.0.5 觀察及 1.0.6 新增實測
- 範圍：SRP 指令、Type／Flags／Data 的 TXT 表示、存檔格文字、疑似貼圖指令、事件上下文、`_system.var.txt`
- 本文件只更新說明，不代表本次有修改解析器、回填程式或已完成尚未確認的 opcode 解碼。

本文件補充而不取代：

- [`FORMAT_NOTES.md`](FORMAT_NOTES.md)：PAC／SRP／VAR 的二進位結構、TXT v4 與回封規則。
- [`SRP_OPCODE_GUIDE.md`](SRP_OPCODE_GUIDE.md)：opcode 分類、已確認用途與待驗證語意。

## 1. TXT 記錄格式原則

每筆 SRP 指令在 TXT 中以三個獨立欄位表示：

```text
Type: 32
Flags: 12
Data: \x03\x00\x42\x47\x30\x33\x30\x30\x5F\x63
```

欄位定義：

- `Type`：SRP 指令標頭中的 UInt16，TXT 使用十進位明文表示。
- `Flags`：SRP 指令標頭中的 UInt16，TXT 使用十進位明文表示。
- `Data`：依完整 `Type + Flags` 組合判斷資料型態；已確認文字使用可讀文字，二進位或尚未確認的資料使用逐位元組 `\xNN` 表示。

完整 opcode 計算方式：

```text
opcode = (Flags << 16) | Type
```

`Type` 與 `Flags` 必須分別保留，不能只用 `Type` 判斷 Data 格式。TXT 中的欄位名稱與十進位數值本身就是明文中繼資料，不應將它們與 Data 合併，也不應在回填時改變原始 Type／Flags。

### Data 呈現規則

1. 已確認為文字的 opcode：Data 解碼成可讀文字，可供翻譯或修改。
2. 已確認為結構化資料的 opcode：未來可依已驗證的欄位規格，以明文欄位呈現；回填時必須可逆還原原始 bytes。
3. 未知或二進位 opcode：以 `\xNN` 完整保留，不因其中含有可列印 ASCII 就直接當成一般文字。
4. 修改任何 Data 時，必須保留 Type、Flags、指令順序及未修改的位元組。

## 2. Type 80：Flags 不同，Data 型態不同

### 2.1 Type 80 / Flags 21：存檔格文字（遊戲實測成功）

完整 opcode：`0x00150050`

原始樣本：

```text
Type: 80
Flags: 21
Data: 出母乳了？
```

使用者將 Data 改為下列內容並完成回填：

```text
Type: 80
Flags: 21
Data: 存檔測試甲
```

遊戲內存檔格成功顯示「存檔測試甲」。目前可確認：

- `Type 80 / Flags 21` 的 Data 是可編輯文字。
- 此文字會用於存檔格顯示，不只是一般劇情對話。
- 回填時保留 `Type: 80`、`Flags: 21`，只替換 Data。
- 不可將它改成 `Type: 0` 或其他指令。

此組合即既有文件所列的訊息 opcode `0x00150050`。本次實測補充的是它在遊戲中的另一種顯示情境：存檔格文字。

### 2.2 Type 80 / Flags 20：二進位資料（用途未明）

完整 opcode：`0x00140050`

樣本：

```text
Type: 80
Flags: 20
Data: \x03\x00
```

目前只確認 Data 是兩個 bytes：`03 00`。尚未確認它代表的狀態、索引或其他參數；不可當成文字翻譯，也不能直接刪除或改寫。

此 opcode 亦出現在 Festival SRP 變體的結構辨識資料中，但這不代表此筆 `03 00` 的欄位意義已經解明。結構辨識與欄位語意必須分開記錄。

**結論：** 不可只依 `Type: 80` 判定 Data 是字串；至少要同時檢查 Flags。

## 3. Type 32 / Flags 12：疑似貼圖／圖片資源指令

完整 opcode：`0x000C0020`

使用者觀察到此組合可能與貼圖顯示或圖片切換有關。現有樣本與換圖時序提高了這個可能性，但尚未完成欄位語意逆向。

### 3.1 短格式樣本

```text
Type: 32
Flags: 12
Data: \x03\x00\x42\x47\x30\x33\x30\x30\x5F\x63

Type: 32
Flags: 12
Data: \x07\x00\x42\x47\x30\x30\x30\x30\x5F\x63

Type: 32
Flags: 12
Data: \x06\x00\x42\x47\x30\x32\x30\x30\x5F\x63

Type: 32
Flags: 12
Data: \x05\x00\x42\x47\x30\x33\x30\x30\x5F\x63
```

可直接確認：

- 每筆 Data 長度為 10 bytes。
- 前 2 bytes 分別為 `03 00`、`07 00`、`06 00`、`05 00`。
- 後 8 bytes 是 ASCII 名稱：`BG0300_c`、`BG0000_c`、`BG0200_c`、`BG0300_c`。
- 使用者指出這四筆對應到相同圖像內容；目前尚未釐清前 2 bytes 的意義。

現階段只將 `BG..._c` 記作資源名稱候選，不推定前兩 bytes 是圖層、索引、優先順序或其他欄位。

### 3.2 長格式樣本

在一段對話及其他指令之後，使用者觀察到畫面換圖，隨後出現以下指令：

```text
Type: 32
Flags: 12
Data: \x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\xFA\x00\xFA\x00\x64\x00\x64\x00\xE8\x03\x66\x6D\x5F\x30\x30\x31\x5F\x31\x30\x30\x33
```

逐位元組計算後，此筆 Data **實際長度為 33 bytes**，欄位位置如下（offset 從 0 起算）：

| Offset | 長度 | 原始內容 | 可直接確認的內容 |
|---|---:|---|---|
| `0x00` | 1 | `01` | 單一位元組，用途未明 |
| `0x01–0x0B` | 11 | `00` × 11 | 連續 11 個零位元組 |
| `0x0C–0x0D` | 2 | `FA 00` | little-endian 整數 250 |
| `0x0E–0x0F` | 2 | `FA 00` | little-endian 整數 250 |
| `0x10–0x11` | 2 | `64 00` | little-endian 整數 100 |
| `0x12–0x13` | 2 | `64 00` | little-endian 整數 100 |
| `0x14–0x15` | 2 | `E8 03` | little-endian 整數 1000 |
| `0x16–0x20` | 11 | ASCII `fm_001_1003` | 資源名稱候選 |

使用者觀察到這筆 Type 32 指令前後的遊戲畫面發生換圖，因此目前可將 `Type 32 / Flags 12` 列為**疑似貼圖／圖片資源顯示或切換指令**。

以下都只是待驗證假設，不能當作已確認欄位名稱：

- `fm_001_1003` 可能是圖片或貼圖資源名稱。
- 250、250、100、100、1000 可能是顯示參數，但還不能分別命名為座標、縮放、圖層或時間。
- 開頭 `01` 與後續零值區的功能尚未確認。

**長度更正：** 早期觀察曾估為 32 bytes；依實際 `\xNN` 序列重新計算，正確長度為 **33 bytes**，資源名稱從 offset `0x16` 開始。

### 3.3 換圖前後的指令上下文

使用者提供的順序如下：

```text
Type: 48
Flags: 1
Data:

Type: 48
Flags: 200
Data: \x00\x00\x0F\x27\x53\x45\x5F\x61\x30\x31\x5F\x30\x30\x30\x35

Type: 0
Flags: 0
Data: 突然，辦公室的門嘩啦一聲被猛地拉開了。

Type: 32
Flags: 12
Data: [前述 33-byte 貼圖候選資料]
```

可確認的 opcode 與資料：

| Type | Flags | 完整 opcode | Data | 目前判斷 |
|---:|---:|---|---|---|
| 48 | 1 | `0x00010030` | 空 | 未知控制指令候選 |
| 48 | 200 | `0x00C80030` | `00 00 0F 27` + ASCII `SE_a01_0005` | 未知二進位資料；字串外觀像音效資源名稱，但未確認 |
| 0 | 0 | `0x00000000` | 一般可讀文字 | 文字訊息 |
| 32 | 12 | `0x000C0020` | 33-byte 樣本 | 疑似貼圖／圖片切換指令 |

`SE_a01_0005` 只記錄為資源名稱候選，不宣稱 `Type 48 / Flags 200` 已被證實是音效播放指令。Type 48 / Flags 1 的空 Data 也不能只憑位置就定義為對話開始或結束。

### 3.4 Type 32 的 TXT 解碼及回填原則

目前 `0x000C0020` 尚未加入已確認的文字 opcode 清單；現行工具會將整段 Data 以 `\xNN` 保留。因此，即使後段包含可列印 ASCII，也不應只抽出資源名稱後丟棄前方二進位欄位。

未來若確認欄位邊界，可設計為結構化明文，例如分別呈現資源名稱及已驗證的參數；但必須同時具備：

- 多筆不同資源名稱、不同數值及不同畫面的對照樣本。
- 欄位 offset、長度、整數端序與有效範圍的確認。
- 只修改單一已確認欄位的遊戲測試。
- TXT → SRP → TXT 的可逆測試，以及未修改資料逐位元組一致驗證。

在完成上述驗證前，維持完整 `\xNN`，不修改 Type 32 的二進位內容。

## 4. Type 16：Effect 名稱與重複出現的控制標記

使用者提供一份 `effect.srp.txt`，共 73 筆指令。這份樣本顯示 `Type 16` 至少有兩種不同的用途，必須依完整 opcode 區分：

### 4.1 Type 16 / Flags 0：ASCII Effect 名稱

完整 opcode：`0x00000010`

樣本：

```text
Type: 16
Flags: 0
Data: \x65\x66\x66\x65\x63\x74\x20\x62\x6C\x61\x63\x6B\x6F\x75\x74\x5F\x6C\x6F\x6E\x67
```

上述 Data 可依 ASCII 解碼為：

```text
effect blackout_long
```

該份 73 筆樣本中觀察到以下 10 個字串：

- `effect blackout_long`
- `effect blackout_short`
- `effect kaisou`
- `effect siten_kirikae`
- `effect scene_end`
- `effect syasei`
- `effect haka`
- `effect zechou`
- `effect siofuki`
- `effect syanyu`

這些是 ASCII 指令／標識字串，不是一般劇情文字。建議未來 TXT 將符合條件的 Data 解碼成明文，方便辨識與研究；回填時以 ASCII 原樣編碼，不能翻譯或改寫 `effect` 名稱，也不能改變大小寫、底線或空白。

安全辨識條件建議先採保守方式：完整 opcode 必須是 `0x00000010`，Data 必須是可列印 ASCII，且字串以 `effect ` 開頭。未符合條件的同 opcode Data 仍應以 `\\xNN` 保留，不應僅憑 Type 16 就全部當成文字。

**現況限制：** Repository `main` 的 `ScriptTextCodec.cs` 尚未把 `0x00000010` 加入文字 opcode，因此目前工具仍會將此 Data 輸出為 `\\xNN`。本節記錄的是已確認可讀的 ASCII 樣本與未來 TXT 表示建議，不代表現行解析器已實作解碼。

### 4.2 Type 16 / Flags 3：重複的空 Data 控制指令

完整 opcode：`0x00030010`

樣本：

```text
Type: 16
Flags: 3
Data:
```

使用者另指出，一般 `.srp.txt` 樣本均在檔案結尾出現這筆空 Data 指令；而 `effect.srp.txt` 同一檔案內會出現多次。這表示它不能只定義成「整個 SRP 檔案的唯一 EOF 標記」。

在這份 73 筆 `effect.srp.txt` 樣本中，該 opcode 共出現 10 次，序號為：

`10、17、25、29、37、46、52、58、66、73`

10 個 `effect ...` 宣告與後續標記的樣本對照如下。序號從 1 起算：

| Effect 指令序號 | 區塊標識字串 | 後續 Type 16 / Flags 3 序號 | 區塊指令筆數（含標識與結束標記） |
|---:|---|---:|---:|
| 2 | `effect blackout_long` | 10 | 9 |
| 11 | `effect blackout_short` | 17 | 7 |
| 18 | `effect kaisou` | 25 | 8 |
| 26 | `effect siten_kirikae` | 29 | 4 |
| 30 | `effect scene_end` | 37 | 8 |
| 38 | `effect syasei` | 46 | 9 |
| 47 | `effect haka` | 52 | 6 |
| 53 | `effect zechou` | 58 | 6 |
| 59 | `effect siofuki` | 66 | 8 |
| 67 | `effect syanyu` | 73 | 7 |

這些標記之間的間隔並不固定；每個區塊包含的指令數也不同。其間可能出現 Type 48、Type 32、Type 80、Type 64 等不同控制資料。因此：

- 不可用固定筆數或固定間隔搜尋這筆指令。
- 不可假設每個區塊內部都有相同的 opcode 序列。
- 不可遇到第一筆 `0x00030010` 就停止整份檔案解析。
- 每一筆都必須保留原始位置、數量及順序。
- 在 `effect.srp` 樣本中，它與前面的 Effect 命令序列呈現區塊邊界關係；但它在引擎內部的正式名稱及控制語意仍未由執行追蹤確認。

目前最穩妥的描述是：**`0x00030010` 是空 Data 的控制指令；在一般 SRP 樣本中觀察為檔案末端記錄，在 `effect.srp` 樣本中則可重複出現，並疑似標示 Effect 區塊結束／分界。** 這是根據使用者提供樣本的觀察，不應擴大成所有遊戲變體的通用語意。

### 4.3 Effect 區塊的 TXT 呈現建議

未來若新增結構化明文表示，建議：

- `Type`、`Flags` 維持獨立十進位欄位。
- 符合上述條件的 `Type 16 / Flags 0` Effect ASCII 字串輸出明文。
- `Type 16 / Flags 3` 保持空 Data，不替它創造文字內容。
- 所有中間 Type／Flags 與二進位 Data 原樣保留；不因 Effect 區塊而合併、刪除或重新排序指令。
- 回封後重新匯出，必須保持 73 筆指令、10 筆空 Data 標記、10 個 Effect 字串與原始順序一致；未修改資料應逐位元組一致。

目前不建議把整個區塊折疊成一行或只保留 `effect ...` 字串，因為區塊內的參數與控制指令仍有未解碼的二進位資料。

## 5. `_system.var.txt`：系統及視窗參數

使用者提供的檔案標頭與部分內容：

```ini
TMRHIRO-VAR-TEXT/3
Encoding: GBK
[GAMESYSTEM]
GAME_TITLE=Ｇカップシスターズ！　By 朝比奈真冬　模型：gemini-2.5-pro　禁止用於任何形式的盈利
BRAND_NAME=マリン
REG_PATH=
SAVE_TYPE=0
SAVE_FOLDER_BRAND=マリン
SAVE_FOLDER_GAME=Ｇカップシスターズ！
DEF_WINDOW_WIDTH=1280
DEF_WINDOW_HEIGHT=720
PLAYER_NAME01=浮間
PLAYER_NAME02=奏介
PLAYER_NAME03=朝比奈
PLAYER_NAME04=真冬
PLAYER_NAME05=奏中

[MESSAGEWINDOW]
MW_DRAW_POS_X=0
MW_DRAW_POS_Y=575
MW_DRAW_WIDTH=1280
MW_DRAW_HEIGHT=124
TEXT_FONT_NAME=SimHei
TEXT_FONT=26
TEXT_COLOR=ffffff
TEXT_READ_COLOR=ffff00
TEXT_LINE_MAX=2
TEXT_MAX=66
TEXT_DRAW_POS_X=125
TEXT_DRAW_POS_Y=30
TEXT_DRAW_NEXT=26
```

目前可將這份內容視為使用者樣本中的遊戲系統參數文字，欄位和值包含：

- `[GAMESYSTEM]`：遊戲標題、品牌、存檔設定、預設視窗尺寸、預設人名、媒體及支援資訊等。
- `[MESSAGEWINDOW]`：訊息視窗位置與大小、字型、字級、顏色、每行字數、文字繪製位置等。
- `DEF_WINDOW_*`：預設視窗尺寸及不同顯示模式尺寸候選。
- `PLAYER_NAME*`：預設玩家姓名欄位。

應保留原始區段名稱、鍵名、大小寫、拼字及數值格式。像 `WINODW_RESET_DISPLAY` 這類原始鍵名即使看起來像拼字錯誤，也不可在格式文件或翻譯流程中擅自更名；值尾端的 `s` 等異常內容也應先視為原始資料。

### 5.1 NP_DRAW_POS_X / NP_DRAW_POS_Y：角色名稱位置實測

使用者測試結果：

| 測試 | X | Y | 觀察 |
|---|---:|---:|---|
| 原始位置 | 160 | 10 | 基準位置 |
| X 測試 | 190 | 10 | 向右移動，使用者目測約 20 單位 |
| Y 測試 | 160 | 0 | 向上移動 10 單位 |

目前可確認方向：

- X 增加：向右。
- Y 增加：向下；Y 減少：向上。

X 從 160 增至 190，數值差為 30，但使用者目測移動約 20；目前不能認定座標數值等於螢幕像素，也還不能確定座標原點是螢幕、訊息視窗或名稱區域。這可能涉及縮放比例或目測誤差，需再以固定基準測試。

## 6. 目前程式支援與本次文件更新範圍

以 Repository `main` 分支目前的 `ScriptTextCodec.cs` 為準：

- 現行匯出已將每筆指令的 `Type`、`Flags` 分別以十進位明文輸出。
- 現行文字 opcode 包含 `0x00150050`、低 16 位為 0 的 opcode，以及 `0x00140010`。
- 因此 `Type 80 / Flags 21`（`0x00150050`）目前已走文字解碼路徑；此次遊戲實測確認它可作為存檔格文字。
- `Type 80 / Flags 20`（`0x00140050`）不屬一般文字 opcode；本次 `03 00` 仍以跳脫 bytes 保留。
- `Type 16 / Flags 0`（`0x00000010`）的 `effect ...` ASCII 樣本目前尚未列入文字 opcode，現行工具仍以 `\xNN` 輸出；本次只新增文件規格建議。
- `Type 16 / Flags 3`（`0x00030010`）為空 Data 控制指令，現行工具會完整保留。
- `Type 32 / Flags 12`（`0x000C0020`）、`Type 48 / Flags 1`（`0x00010030`）及 `Type 48 / Flags 200`（`0x00C80030`）目前未列入文字 opcode，Data 仍以 `\xNN` 保護。
- 本次更新只整理文件，沒有修改這些程式判斷或增加 Type 32 解碼。

## 7. 後續最小測試清單

- [x] `Type 80 / Flags 21`：修改 Data 後，遊戲存檔格顯示修改後文字「存檔測試甲」。
- [x] `NP_DRAW_POS_X/Y`：確認 X 增加向右、Y 減少向上。
- [ ] `Type 80 / Flags 20`：找出 `03 00` 對應的遊戲狀態或數值用途；不可先修改猜測。
- [ ] `Type 32 / Flags 12`：收集更多貼圖切換前後的樣本，對照資源名稱及畫面。
- [ ] `Type 32 / Flags 12`：在備份副本中只改動已確認的資源名稱，觀察是否切換到另一張圖；未確認前不改動數值欄位。
- [ ] `Type 16 / Flags 0`：以更多 effect.srp 樣本確認 `effect ` ASCII 識別規則，並測試明文輸出／ASCII 回封是否逐位元組一致。
- [ ] `Type 16 / Flags 3`：比較一般 SRP 與不同 effect.srp，確認其是否為可重複的區塊終止／分界控制指令。
- [ ] `Type 48 / Flags 200`：找出 `SE_a01_0005` 對應的資源檔及指令效果。
- [ ] `NP_DRAW_POS_X/Y`：再以固定參考點測試 +10、+20，確認座標比例及原點。

---

本文件中的「已實測」只適用於所記錄的遊戲版本及樣本，不代表所有 Tmr-Hiro 遊戲版本都有完全相同的 opcode 用途。對尚未確認的資料，最安全的原則仍是保留原始 Type、Flags、Data bytes 與指令順序。
