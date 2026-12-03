# ExeTextLab Patch Profile 格式（version 1）

修補設定為 UTF-8 JSON。建議至少設定來源檔 `file_size` 與 `sha256`，讓設定只能套用到已分析的特定檔案。

```json
{
  "format": "exetextlab-patch-profile",
  "profile_version": 1,
  "profile_name": "範例：CP932 字串轉 GBK",
  "target": {
    "file_size": 123456,
    "sha256": "請填入來源 EXE 的 SHA-256"
  },
  "patches": [
    {
      "offset": "0x1234",
      "original_hex": "90 DD 92 E8 00",
      "replacement_text": "配置",
      "encoding": "gbk",
      "terminator_hex": "00",
      "padding_hex": "00",
      "description": "將確認提示文字轉為 GBK"
    }
  ]
}
```

欄位說明：

- `offset`：檔案偏移（File Offset），可用十進位整數或 `0x` 十六進位字串。
- `original_hex`：原始 EXE 在該位置的完整預期位元組；必須與輸入檔完全相符。
- `replacement_text`：欲寫入的文字；工具會以 `encoding` 嚴格編碼。
- `encoding`：Python 編碼名稱，例如 `cp932`、`gbk`、`big5`、`utf-16le`。
- `terminator_hex`：字串終止符。ANSI C 字串常用 `00`；UTF-16LE 常用 `00 00`。
- `padding_hex`：單一填充位元組，預設 `00`。替換結果不足原始空間時，以此補齊。
- `replacement_hex`：也可直接指定與 `original_hex` 完全等長的十六進位替換資料；此時不使用文字編碼欄位。
- `target.file_size`、`target.sha256`：可選，但強烈建議填入。設定後會嚴格比對。

## 安全限制

1. 每筆替換資料必須和原始區間等長；不支援隱式擴張或縮短。
2. 所有原始位元組必須吻合，任何一筆不符就整批停止，不會輸出部分修改檔。
3. 修補區間不可重疊。
4. 輸出必須是新路徑，來源檔不會被覆蓋；既有輸出檔也不會被覆蓋。
5. 這個格式不更新 PE Resource Directory、RVA、Relocation 或程式碼參照。不得用它直接改變可變長度 Dialog／Menu／Version 資源。
