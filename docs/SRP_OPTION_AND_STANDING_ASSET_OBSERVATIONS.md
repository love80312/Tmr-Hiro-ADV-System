# SRP 選項、分支標籤與立繪資源觀察

- 觀察日期：2026-12-04
- 適用範圍：目前取得的 Tmr-Hiro ADV System SRP 樣本
- 文件性質：實際樣本整理、參考解析器比對及待驗證假設
- 實作狀態：**僅更新研究文件；沒有修改解析器、TXT v4 格式或回封邏輯**

本文件整理一段包含選項文字、識別標籤及立繪／圖片參數候選的 SRP 指令序列。重點是確認選項指令的結構，並記錄選項標籤與後續資源識別字串的共現情形；不將尚未驗證的指令關係寫成確定的分支流程。

---

## 1. 使用者提供的原始樣本

```text
Type: 0
Flags: 0
Data: 該怎麼回答呢……。

Type: 16
Flags: 20
Data: \x00\x00\x02 d說實話,select_01 d誇獎她,select_02

Type: 16
Flags: 0
Data: \x73\x65\x6C\x65\x63\x74\x5F\x30\x31

Type: 16
Flags: 4
Data: \x00\x05\x00\xC8\x00\x00\x00\x01\x73\x74\x61\x6E\x64\x5F\x32\x33\x34\x34

Type: 16
Flags: 4
Data: \x00\x05\x00\xC8\x00\x01\x00\x01\x73\x74\x61\x6E\x64\x5F\x32\x33\x34\x34\x5F\x42

Type: 16
Flags: 0
Data: \x73\x74\x61\x6E\x64\x5F\x32\x33\x34\x34

Type: 32
Flags: 203
Data: \x01\x00\x01\x2C\x66\x6D\x5F\x43\x30\x32\x61\x5F\x30\x33\x5F\x32\x5F\x30\x5F\x30\x5F\x30\x33\x2F\x2D\x33\x36\x32\x2F\x30\x2E\x35\x30\x2F\x30\x2E\x35\x30

Type: 16
Flags: 1
Data: \x01\x01\x73\x74\x61\x6E\x64\x5F\x32\x33\x34\x34\x5F\x65\x6E\x64

Type: 16
Flags: 0
Data: \x73\x74\x61\x6E\x64\x5F\x32\x33\x34\x34\x5F\x42

Type: 32
Flags: 203
Data: \x01\x00\x01\x2C\x66\x6D\x5F\x43\x30\x32\x62\x5F\x30\x33\x5F\x32\x5F\x30\x5F\x30\x5F\x30\x33\x2F\x2D\x33\x36\x32\x2F\x30\x2E\x35\x30\x2F\x30\x2E\x35\x30

Type: 16
Flags: 1
Data: \x01\x01\x73\x74\x61\x6E\x64\x5F\x32\x33\x34\x34\x5F\x65\x6E\x64

Type: 16
Flags: 0
Data: \x73\x74\x61\x6E\x64\x5F\x32\x33\x34\x34\x5F\x65\x6E\x64
```

## 2. 選項指令：已可確認的部分

### 2.1 完整 opcode

選項記錄：

```text
Type: 16
Flags: 20
Data: \x00\x00\x02 d說實話,select_01 d誇獎她,select_02
```

Type／Flags 合併後：

- Type 16 = `0x0010`
- Flags 20（十進位）= `0x0014`
- 完整 opcode = `0x00140010`

這正是目前 TmrHiroStudio 與參考解析器辨識的選項 opcode。參考解析器的選項文字起點會跳過前方 3 bytes，並以 ` d選項文字,標籤` 的形式尋找選項項目。

參考來源：  
[VNTextPatch-net8：TmrHiroAdvSystemCodeScript.cs](https://github.com/rafael-vasconcellos/VNTextPatch-net8/blob/master/VNTextPatch.Shared/Scripts/TmrHiroAdvSystem/TmrHiroAdvSystemCodeScript.cs)

### 2.2 前 3 bytes 控制前綴

原始 Data 開頭：

```text
00 00 02
```

可確認它是選項文字之前的 3-byte 前綴；目前參考解析器亦將這 3 bytes 排除於選項文字範圍之外。

最後一個 byte `02` 與本筆出現的兩個選項項目數量相同：

1. `說實話`，標籤 `select_01`
2. `誇獎她`，標籤 `select_02`

這是值得追蹤的關聯，但目前只有這一筆樣本，因此**不能直接把 `02` 定義成選項數量**。前綴其餘欄位及最後 byte 的正式語意仍未知，應維持原始 bytes。

### 2.3 選項項目與標籤

| 順序 | 選項文字 | 後方標籤 |
|---:|---|---|
| 1 | `說實話` | `select_01` |
| 2 | `誇獎她` | `select_02` |

參考解析器使用的規則可概括為：

```text
 d<選項文字>,<標籤>
```

樣本中的兩個項目都符合這個形式。逗號前是可供玩家閱讀的選項文字；逗號後是 ASCII 標籤候選。

目前可以確認的是格式與參考解析器規則吻合；尚未確認標籤是否一定是跳轉目的地、是否能引用其他檔案中的指令位置，或是否有其他控制用途。

---

## 3. `select_01`：分支標籤候選

選項記錄後緊接著一筆：

```text
Type: 16
Flags: 0
Data: select_01
```

完整 opcode：

```text
0x00000010
```

Data 是可列印 ASCII 識別字串，內容與第一個選項的標籤完全相同。

這形成一個有意義的樣本關聯：

- 選項 1 的標籤：`select_01`
- 後續 Type 16／Flags 0 的識別字串：`select_01`

因此，`select_01` **可能是腳本標籤或分支入口識別碼**。但單一樣本只能證明字串相同且順序相鄰，不能證明該筆記錄就是分支入口，也不能證明遊戲一定會由此處開始執行選項 1 的分支。

第二個標籤 `select_02` 在目前提供的片段中沒有看到同名的 Type 16／Flags 0 記錄。這可能是因為片段不完整、另一分支位於其他位置，或標籤透過其他方式處理；目前不做推斷。

---

## 4. `stand_2344` 與 `stand_2344_B`：立繪識別字串候選

### 4.1 Type 16／Flags 4

第一筆：

```text
Type: 16
Flags: 4
Data: \x00\x05\x00\xC8\x00\x00\x00\x01stand_2344
```

第二筆：

```text
Type: 16
Flags: 4
Data: \x00\x05\x00\xC8\x00\x01\x00\x01stand_2344_B
```

完整 opcode 都是：

```text
0x00040010
```

兩筆 Data 都由 8-byte 前綴及 ASCII 字串構成：

| 欄位 | 第一筆 | 第二筆 |
|---|---|---|
| Data 前 8 bytes | `00 05 00 C8 00 00 00 01` | `00 05 00 C8 00 01 00 01` |
| 尾端 ASCII | `stand_2344` | `stand_2344_B` |

可直接確認：

- 兩筆共用相同的 opcode。
- 兩筆都有 8-byte 前綴。
- 前綴中 offset 5 的 byte 不同（第一筆 `00`、第二筆 `01`）。
- 尾端字串分別為 `stand_2344` 與 `stand_2344_B`。

字串名稱看起來像立繪／站姿資源識別碼，但這仍是名稱外觀推測。8-byte 前綴的各欄位意義尚未確認，不應替它們命名為圖層、人物索引、顯示狀態或優先順序。

### 4.2 Type 16／Flags 0 的相同字串

後續也出現：

```text
Type: 16
Flags: 0
Data: stand_2344
```

以及：

```text
Type: 16
Flags: 0
Data: stand_2344_B
```

這兩筆分別與前述 Type 16／Flags 4 記錄中的尾端 ASCII 名稱相同。

因此目前至少有兩種完整 opcode 使用這些識別字串：

- `0x00040010`：前方有 8 bytes 二進位資料，後方接名稱。
- `0x00000010`：Data 為純 ASCII 識別字串。

不可只因字串相同，就把兩種 opcode 視為同一筆資料或同一種功能。

---

## 5. Type 32／Flags 203：圖片／效果參數候選

完整 opcode：

```text
0x00CB0020
```

### 5.1 第一筆

原始 Data：

```text
01 00 01 2C 66 6D 5F 43 30 32 61 5F 30 33 5F 32 5F 30 5F 30 5F 30 33 2F 2D 33 36 32 2F 30 2E 35 30 2F 30 2E 35 30
```

後段 ASCII：

```text
fm_C02a_03_2_0_0_03/-362/0.50/0.50
```

### 5.2 第二筆

後段 ASCII：

```text
fm_C02b_03_2_0_0_03/-362/0.50/0.50
```

兩筆可直接比較：

| 項目 | 第一筆 | 第二筆 |
|---|---|---|
| 完整 opcode | `0x00CB0020` | `0x00CB0020` |
| Data 前 4 bytes | `01 00 01 2C` | `01 00 01 2C` |
| 資源名稱候選 | `fm_C02a_03_2_0_0_03` | `fm_C02b_03_2_0_0_03` |
| 後續參數字串 | `-362/0.50/0.50` | `-362/0.50/0.50` |

可確認兩筆 opcode、Data 前綴及尾端參數字串相同，只有資源識別字串中的 `C02a`／`C02b` 不同。

`-362`、`0.50`、`0.50` 可能是位置、縮放或其他顯示參數，但目前沒有足夠樣本證實欄位定義。不得直接將其標示為 X 座標或縮放倍率，也不可在翻譯或回封時擅自改動。

這個 opcode 已在現有專案註解中列為「圖片／效果參數候選」；本次樣本可補充它與 `fm_C02a`、`fm_C02b` 兩種名稱的共現情況。

---

## 6. Type 16／Flags 1：`stand_2344_end` 候選標記

樣本中兩次出現：

```text
Type: 16
Flags: 1
Data: \x01\x01stand_2344_end
```

完整 opcode：

```text
0x00010010
```

Data 前方為 `01 01`，後方 ASCII 為 `stand_2344_end`。

此記錄分別出現在兩筆 Type 32／Flags 203 圖片／效果參數候選之後。字串包含 `_end`，可能表示某個立繪或效果區段的結束標記，但這只是命名與位置上的線索：

- 尚未確認它是否結束立繪顯示、圖片效果、動畫或其他區塊。
- 尚未確認前方 `01 01` 的欄位意義。
- 不可因為 `_end` 字樣，就直接視為通用指令終止符。

最後還有一筆 Type 16／Flags 0，Data 同樣為 `stand_2344_end`。這與前述 Flags 1 記錄是不同 opcode，必須分開保留。

---

## 7. 樣本序列能支持與不能支持的結論

### 可以確認

1. `Type 16／Flags 20` 是完整 opcode `0x00140010`，符合已知的選項指令格式。
2. 選項 Data 前方有 3 bytes：`00 00 02`。
3. 文字欄位包含兩個選項：
   - `說實話,select_01`
   - `誇獎她,select_02`
4. 後續出現 Type 16／Flags 0 的 `select_01`，與第一個選項標籤相同。
5. `stand_2344`、`stand_2344_B` 在 Type 16／Flags 4 與 Flags 0 的資料中重複出現。
6. Type 32／Flags 203 的兩筆資料使用相同前綴與數值尾段，資源字串只有 `C02a`／`C02b` 不同。
7. `stand_2344_end` 同時出現在 Type 16／Flags 1 與 Flags 0，不能忽略 Flags 差異。

### 尚不能確認

- `00 00 02` 的 `02` 是否就是選項數量。
- `select_01` 是否為實際跳轉目的地，以及 `select_02` 的分支位置。
- `stand_2344` 是否一定是立繪資源、人物狀態或站姿。
- Type 16／Flags 4 前方 8 bytes 的欄位定義。
- Type 32／Flags 203 的 `-362/0.50/0.50` 各自代表什麼。
- `stand_2344_end` 是否具有真正的區段結束功能。
- 這些指令是否一定都屬於同一選項分支，而非只是同一段腳本中的相鄰事件。

---

## 8. 對 TmrHiroStudio 的處理原則

本次文件更新不要求修改工具：

- `0x00140010` 繼續依現有規則保留前三個控制 bytes，將後續選項文字解碼；不改變前綴。
- `select_01`、`select_02` 等純 ASCII 識別字串，維持原樣，不自動翻譯。
- `0x00040010`、`0x00010010` 及 `0x00CB0020` 的未知前綴與參數，維持完整 `\\xHH` 保護。
- 不依指令相鄰順序自動建立或重排分支。
- 不將立繪名稱與選項標籤合併成一個欄位。
- 未確認前，不自動把 Type 16／Flags 1 的 `stand_2344_end` 解讀成通用終止指令。

**優先目標仍是未修改 TXT 可以逐位元組還原。** 任何未來的選項結構化抽取，都應另外設計可逆欄位與測試，不能用字串替換取代未知二進位欄位。

---

## 9. 後續最小驗證清單

### 選項與分支

- [ ] 收集只有一個選項及三個以上選項的樣本，對照前 3 bytes，確認 `02` 是否為選項數量。
- [ ] 找到同一選項組的 `select_02` 後續位置，確認標籤與目標記錄的對應方式。
- [ ] 比較 `select_01` 標籤記錄在不同檔案中的位置，確認它是分支入口、一般識別字串或其他用途。
- [ ] 在副本中只改選項顯示文字、不改標籤，確認遊戲選項顯示及選擇結果都正常。
- [ ] 不改變前綴與標籤，先驗證選項文字長度變動是否可安全回封。

### 立繪與效果

- [ ] 找到 `stand_2344`、`stand_2344_B` 對應的實際圖片或資源。
- [ ] 對照 Type 16／Flags 4 的 8-byte 前綴，確認 offset 5 變化是否對應兩種狀態。
- [ ] 比較 `C02a` 與 `C02b` 在遊戲中的實際圖像差異。
- [ ] 只在副本中更換已確認的資源名稱，確認 Type 32／Flags 203 的資源引用作用。
- [ ] 以同一個事件的完整前後文確認 `stand_2344_end` 的作用範圍。

每次實驗都應保留原始檔與未修改對照版本。未知 opcode 的 Data、原始指令順序及所有未修改 bytes 必須保持不變。

---

## 10. 參考來源

- [VNTextPatch-net8：TmrHiroAdvSystemCodeScript.cs](https://github.com/rafael-vasconcellos/VNTextPatch-net8/blob/master/VNTextPatch.Shared/Scripts/TmrHiroAdvSystem/TmrHiroAdvSystemCodeScript.cs) — 參考其 Tmr-Hiro CodeScript 的選項文字起點（跳過 3 bytes）、選項項目正規表示式及標籤保留方式。
- [TmrHiroStudio：ScriptTextCodec.cs](https://github.com/love80312/Tmr-Hiro-ADV-System/blob/main/src/TmrHiroStudio/Core/ScriptTextCodec.cs) — 本專案目前 SRP TXT 匯出及回填規則。
- [SRP opcode 與 Type／Flags 用途指南](SRP_OPCODE_GUIDE.md) — 完整 opcode 分類及未知資料保護原則。
- [SRP Ruby 與圖片進場動畫觀察](SRP_RUBY_AND_IMAGE_ANIMATION_OBSERVATIONS.md) — 同日新增的 Ruby 標記與 Type 32／Flags 501 觀察。

本文件描述的 opcode 語意只適用於目前取得的樣本與參考實作所支持的範圍；不代表所有 Tmr-Hiro 遊戲版本都使用相同分支、資源或控制規則。
