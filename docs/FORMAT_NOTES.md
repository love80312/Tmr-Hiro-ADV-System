# 格式實作筆記（SRP opcode 修正版）

## PAC

PAC 標頭共 7 bytes：

| 欄位 | 型別 | 長度 |
|---|---:|---:|
| 資源數量 | Int16 little-endian | 2 |
| 固定檔名欄位長度 | Byte | 1 |
| Data offset | UInt32 little-endian | 4 |

版本判斷：

- V1：`data_offset = 7 + count × (name_length + 8)`；每筆 index 為檔名 + UInt32 相對位移 + UInt32 資源長度。
- V2：`data_offset = 7 + count × (name_length + 12)`；每筆 index 為檔名 + Int64 相對位移 + UInt32 資源長度。
- 檔名以固定長度 CP932 位元組儲存。
- 絕對位置為 `data_offset + relative_offset`；所有資源範圍必須在檔案內。
- manifest 保存原始名稱 bytes、資源順序及 PAC 版本。

### PAC 內 SRP 的儲存層

SRP 的 PAC 儲存層 nibble swap 只作用在每筆指令 Data，不作用在 UInt32 count、UInt16 length、Type 或 Flags。解包與回封各執行一次相同的可逆 nibble swap。PAC 解包後的 `.srp` 已是完成這一層還原的資料，SRP → TXT 不應再執行第二次交換。

### 獨立 PAC 儲存態 BIN → TXT

除 PAC 封包內自動辨識與解包外，GUI 另有一條受控的直接 BIN 匯出路徑：

- 單檔 `.bin` 只允許用於「SRP → TXT」或「SRP + VAR → TXT」；「VAR → TXT」不接受 BIN。
- 資料夾模式遞迴掃描候選檔案，只納入通過 `ScriptCodec.LooksLikePacSrp` 完整 SRP 結構辨識的 `.bin`。無效或截斷候選會被排除；單檔模式則直接拒絕。
- 匯出時會再次讀取並驗證 BIN，通過後呼叫 PAC 儲存層轉換，只對每筆指令 Data 還原 nibble swap。
- 輸出檔名為來源檔名加 `.srp.txt`；TXT 使用 UTF-8 無 BOM，SRP Data 依使用者選定的編碼解碼，並將編碼資訊寫入 TXT 標頭。
- 目前輸入契約是 **PAC 儲存態 SRP 候選**。已經由 PAC 解包流程輸出的 `.srp` 已完成 nibble 還原，應沿用一般 SRP 匯出，不要改名成 `.bin` 後再輸入。

**狀態辨識限制：** 目前獨立 BIN 包裝器以完整 SRP 簽章判斷是否接受候選，接著一律執行一次 PAC Data nibble swap；它不是「自動判斷已儲存態或已解包態」的狀態偵測器。尤其受控 `00_00.bin` 結構辨識本身可能同時辨認儲存態與已解包態結構，因此不可將已解包 bytes 改副檔名成 `.bin` 後送入此流程。需要支援已解包態 BIN 時，必須先有能可靠區分兩種狀態的獨立證據與樣本，再新增明確處理，不可猜測。

## SRP

SRP 由 UInt32 count 欄位開始，後續每筆指令格式如下：

| 欄位 | 型別 | 長度 |
|---|---|---:|
| Length | UInt16 little-endian | 2 |
| Type | UInt16 little-endian | 2 |
| Flags | UInt16 little-endian | 2 |
| Data | bytes | `Length - 4` |

Length 計算 Type、Flags 與 Data 的總長度，不包含前方 Length 本身。

### Festival SRP 變體

目前程式另外辨識一種以 FES_START 開頭的 Festival SRP 變體。它不是所有 SRP 共用的起始／結尾規則，辨識條件如下：

- 第一筆記錄 Length = 13、Type = 16、Flags = 0，Data 長度為 9 bytes。
- 第一筆 Data 在 PAC 儲存態經 nibble swap 還原後為 ASCII「FES_START」；已解包的 SRP 則直接保存該字串。
- 完整指令流至少有 4 筆，並包含訊息 opcode 0x00150050 及 Festival 控制 opcode 0x00140050。
- 最後一筆為 Type = 16、Flags = 3、空 Data。

這些條件是目前辨識此變體的結構簽章。0x00140050 目前只用於 Festival 結構確認，尚未將其完整語意解碼成可編輯欄位。不要把它與選項 opcode 0x00140010 混為一談。

PAC 儲存層仍只對每筆指令的 Data 執行 nibble swap；count、length、Type、Flags 不變。標準 SRP 的既有辨識規則維持不變，也不會要求一般 SRP 一定要有上述 Festival footer。

### Opcode 與文字分類

Type 與 Flags 必須合併成一個 32-bit opcode：

```text
opcode = (Flags << 16) | Type
```

Type 是 opcode 的低 16 位，Flags 是高 16 位。不可只依 Type 分組，因為相同 Type 搭配不同 Flags 會形成不同 opcode。

已由上游 SExtractor／VNTextPatch 程式碼確認的文字分類條件：

| Opcode 條件 | 參考實作的分類 | 目前程式的處理 |
|---|---|---|
| `opcode == 0x00150050` | 訊息 | Data 依 TXT 標頭指定的編碼解碼；不擅自拆分內部欄位 |
| `(opcode & 0x0000FFFF) == 0` | 文字訊息（VNTextPatch 分類為 Message） | Data 依指定編碼解碼；Flags 的具體語意不由此條件判斷 |
| `opcode == 0x00140010` | 選項 | 前 3 bytes 保留為控制欄位，其餘解碼為選項文字 |
| `opcode == 0x00140050` | Festival SRP 變體的結構辨識條件之一 | 用來確認 Festival 結構；目前仍以未知／控制資料方式保留 |
| 其他 opcode | 尚未確認或其他控制指令 | Data 以 `\xHH` 表示，回編時還原原始 bytes |

注意：0x00140010（選項）與 0x00140050（Festival 結構辨識條件）不是同一種指令。兩者 Flags 都是 0x0014，但 Type 分別是 0x0010 與 0x0050，不能只靠單一欄位判斷功能。

### Type 0 的 Flags：目前樣本觀察

目前觀察到 `Type: 0` 可能承載旁白或角色對話；以下是依使用者提供的遊戲樣本提出的暫定對照，尚未經多檔案統計或遊戲執行驗證：

| Type | Flags | 完整 opcode | 暫定語意 | 證據狀態 |
|---:|---:|---|---|---|
| 0 | 0 | `0x00000000` | 旁白 | 樣本觀察，待更多樣本確認 |
| 0 | 2 | `0x00020000` | 主角對話 | 樣本觀察，待更多樣本確認 |
| 0 | 3 | `0x00030000` | 其他角色對話 | 樣本觀察；常伴隨逗號後的附加字串 |

這三種組合的低 16 位都是 0，因此目前工具會將它們全部當作文字指令解碼。程式尚未依 Flags 將文字分成旁白、主角或其他角色，也不會因此改變 TXT 結構。上表是待驗證的格式研究筆記，不代表解析器已實作說話者分類。

### 逗號分隔欄位與疑似語音識別字串

參考實作 VNTextPatch 對文字訊息呼叫 `SplitMessage()`：當 Data 含逗號時，會把第一欄當成 `CharacterName`，第二欄當成 `Message`。它的 `JoinMessage()` 修改前兩欄時，會保留原字串中第二欄以後的其他欄位。

樣本：

```text
Type: 0
Flags: 3
Data: 澪,嗯。老哥……她们两个的事……就拜托你了？,C03a00120005
```

依照參考實作的拆分方式，可暫時解讀為：

- `澪`：名稱欄位，參考實作將第一欄視為角色名稱。
- `嗯。老哥……她们两个的事……就拜托你了？`：對話文字欄位。
- `C03a00120005`：額外欄位。因為它常出現在對話後方，可能是語音／音檔識別字串，但目前尚未找到足以確認其格式或對應檔案的證據。

不可因為字串外觀或出現位置就直接認定第三欄一定是語音檔名。多個逗號欄位的意義及欄位數量可能依遊戲或指令而異；應保留所有欄位及原始順序。

目前本工具不會把 Data 自動拆成名稱、訊息、語音欄位，整段仍依指定編碼解碼與回寫。翻譯時應避免刪除、翻譯或重排無法確認用途的尾端欄位，尤其是 `C...` 字串。

### Type 48／Flags 1：空 Data 控制指令候選

目前取得的樣本：

```text
Type: 48
Flags: 1
Data:
```

合併後的完整 opcode 為 `0x00010030`。它不符合目前已知的文字指令條件（0x00150050、低 16 位為 0、0x00140010），因此目前應視為未知／控制指令，不應當成對話文字。

因為這筆指令的 Data 為空，而且目前觀察到它只在特定區塊出現，因此有可能是對話區塊的控制標記，例如新對話區塊開始、對話區塊結束或區塊分隔。但目前只有單一類型的樣本觀察，無法確認其方向或實際執行效果。

驗證時應記錄它在多個 SRP 中的指令序號、前後各 5～10 筆指令、是否緊鄰 `Type 0` 的 Flags 0／2／3 文字、是否位於檔案開頭或結尾，以及出現次數。未取得更多樣本前，保留原始 Type、Flags 與空 Data，不新增開始／結束語意，也不修改解析器。

此 opcode `0x00010030` 與 Festival 變體末端的 `Type 16／Flags 3／空 Data` 是不同指令，不可混為同一種 footer。

### 選項指令的控制前綴

0x00140010 的 Data 前 3 bytes 是控制欄位，不是選項文字。TXT 會將它們以 `\xHH` 形式保留，後續 Data 才作為文字處理。翻譯時不應修改這 3 bytes；對後續文字中可能存在的標籤、跳轉目標或分隔符，也應先確認語法再修改。

### 記錄數與結尾

- UInt32 count 會保存在 TXT v4 的 `HeaderCount` 欄位。
- 實際解析以每筆 Length 與檔案邊界為準，持續解析至 EOF。
- 不強制要求 `Type 16／Flags 3／空 Data` 作為所有版本共用的必要 footer；遇到這種記錄時仍會當作一般未知指令保留。
- 未修改指令筆數時保留原始 HeaderCount；新增／刪除指令後才將 HeaderCount 更新為實際筆數。
- 任何指令標頭截斷、Length 小於 4、Data 越界或指令數超過安全上限都會拒絕解析。

### SRP TXT v4

```text
TMRHIRO-SRP-TEXT/4
Encoding: GBK
HeaderCount: 3
ParsedCount: 3

Type: 0
Flags: 0
Data: 在迷迷糊糊中……
```

- `Encoding`：`CP932`、`GBK`／`CP936`、`UTF8` 或 `RAW`。
- `HeaderCount`：來源檔案開頭 UInt32 原值。
- `ParsedCount`：實際依指令長度解析出的筆數。
- TXT 檔案本身以 UTF-8 輸出；`Encoding` 指 SRP Data 編碼。
- 不再有新格式 `Transform` 欄位。PAC 解包已處理儲存層 nibble swap。
- 不能可靠解碼或不能同 bytes 往返的字元以 `\xHH` 保留。
- 選項前三個控制 bytes 以 `\xHH` 保留。
- 未知指令 Data 僅接受連續 `\xHH` 表示，避免誤將二進位內容當成可編輯文字。

### 舊 SRP TXT 相容

- `TMRHIRO-SRP-TEXT/1`、`/2`、`/3` 仍可匯入。
- 舊 v2／v3 的 `Transform: NONE` 或 `NIBBLE_SWAP` 會依舊格式反向處理；其舊文字分類維持 Type 0／1，Type 2／3 仍要求 `\xHH` 二進位表示。
- 舊 v1 與沒有工具標頭的 croCKer TXT 保留各自舊版 Type 0／1／2／3 相容路徑；無標頭 croCKer TXT 仍採 CP932／nibble-swap 相容處理。
- 新匯出一律使用 v4，不再輸出第二層 Transform 選項。

## VAR

- 記錄格式：UInt16 byte length + byte payload。
- 最後一筆必須為 ASCII `[END]`。
- 新建每筆長度不得超過 32767 bytes。
- VAR TXT v3 格式與既有讀寫方式保留，不受本次 SRP opcode 補充影響。

## 不做的假設

- 不以 `cn.pac`／`jp.pac` 檔名決定每一筆 SRP Data 的文字編碼。
- 不將所有 Type 80、Type 16 或其他單一 Type 一概視為同一種內容。
- 不把所有 SRP 變體都強制套用同一種 footer。
- 不將 Fortune Cookie Select 的逐行 `0x0A` 加密格式套用至此 SRP 指令流。
- 不將未知 opcode 的二進位參數猜測成文字。
- 不因 `Flags` 的樣本分布，就將旁白／主角／其他角色分類視為已確認的通用規則。
- 不將 `Type 48／Flags 1` 的空 Data 指令直接定義為對話開始或結束標記。
- 不將 `C...` 等尾端字串直接認定為語音檔名；確認前完整保留。
- 不將所有 `.bin` 一律當作 SRP；直接 BIN → TXT 必須通過受控結構辨識，並遵守 PAC 儲存態輸入限制。
- 不把已解包 `.srp` 改名成 `.bin` 後再執行直接 BIN 的 nibble swap。
