using System;
using System.IO;
using System.Linq;
using System.Text;
using TmrHiroStudio.Core;

namespace TmrHiroStudio.Tests
{
    /// <summary>
    /// Regression coverage for the guarded 00_00.bin SRP-like variant.
    /// Real samples: Japanese CP932 test/00_00.bin and Simplified Chinese CP936 test/CN00_00.bin.
    /// </summary>
    internal static class Srp00BinVariantTests
    {
        public static void RunAll(Action<string, Action> run)
        {
            if (run == null) throw new ArgumentNullException(nameof(run));
            run("00_00.bin 日文 CP932 變體辨識及 PAC／TXT 無損往返", Test00_00BinVariantPacRoundTrip);
            run("CN00_00.bin 簡中 CP936 變體辨識及 PAC／TXT 無損往返", TestCN00_00BinVariantPacRoundTrip);
        }

        private static void Test00_00BinVariantPacRoundTrip()
        {
            string samplePath = FindSamplePath("00_00.bin");
            byte[] pacStoredSrp = File.ReadAllBytes(samplePath);

            Assert(pacStoredSrp.Length == 1053, "00_00.bin 樣本大小不是預期的 1053 bytes。");
            Assert(BinaryUtil.ReadUInt32(pacStoredSrp, 0) == 60, "00_00.bin HeaderCount 不是 60。");
            Assert(ScriptCodec.HasPacSrpSignature(pacStoredSrp.Take(32).ToArray()),
                "00_00.bin 的快速前綴未被辨識。");
            Assert(ScriptCodec.HasPacSrpSignature(pacStoredSrp),
                "00_00.bin 的新變體簽章未被辨識。");
            Assert(ScriptCodec.LooksLikePacSrp(pacStoredSrp),
                "00_00.bin 未通過完整變體結構驗證。");

            byte[] mismatchedCount = (byte[])pacStoredSrp.Clone();
            Buffer.BlockCopy(BitConverter.GetBytes(59u), 0, mismatchedCount, 0, 4);
            Assert(!ScriptCodec.LooksLikePacSrp(mismatchedCount),
                "00_00 受控變體的 HeaderCount 不一致時必須拒絕辨識。");

            var storedInstructions = ScriptCodec.ReadSrpInstructions(pacStoredSrp);
            Assert(storedInstructions.Count == 60, "00_00.bin 實際指令數不是 60。");

            byte[] decodedSrp = ScriptCodec.TransformPacScriptLayer(pacStoredSrp);
            Assert(ScriptCodec.LooksLikePacSrp(decodedSrp),
                "已解包態 00_00 SRP 未通過變體結構驗證。");

            var decodedInstructions = ScriptCodec.ReadSrpInstructions(decodedSrp);
            Assert(decodedInstructions.Count == storedInstructions.Count,
                "nibble swap 前後指令數改變。");
            for (int i = 0; i < storedInstructions.Count; i++)
            {
                SrpInstruction before = storedInstructions[i];
                SrpInstruction after = decodedInstructions[i];
                Assert(before.Type == after.Type && before.Flags == after.Flags,
                    "nibble swap 改變了 Type／Flags，指令序號：" + (i + 1));
                Assert(before.Data.Length == after.Data.Length,
                    "nibble swap 改變了 Data 長度，指令序號：" + (i + 1));
                for (int j = 0; j < before.Data.Length; j++)
                {
                    byte expected = BinaryUtil.SwapNibbles(before.Data[j]);
                    Assert(after.Data[j] == expected,
                        "nibble swap 寫入了非預期 Data，指令／Data offset：" + (i + 1) + "/" + j);
                }
            }

            string text = ScriptTextCodec.DecompileSrp(decodedSrp, "CP932");
            Assert(text.Contains("【あずさルート分岐の選択肢までスキップしますか？】"),
                "00_00.bin 第一段 CP932 訊息未正確解碼。");
            Assert(text.Contains("【あずさルート】が開放されました。初めからプレイしてみてください。"),
                "00_00.bin 第二段 CP932 訊息未正確解碼。");

            byte[] rebuiltSrp = ScriptTextCodec.CompileSrp(text);
            AssertBytesEqual(decodedSrp, rebuiltSrp,
                "00_00.bin 未修改 TXT → SRP 未能逐位元組還原已解包資料。");
            AssertBytesEqual(pacStoredSrp, ScriptCodec.TransformPacScriptLayer(rebuiltSrp),
                "00_00.bin 未修改 TXT → SRP → PAC 儲存態未能逐位元組還原原始資料。");

            // 僅有前三筆相同前綴仍不足以接受；移除資源標籤簽章後必須拒絕。
            byte[] falsePositive = (byte[])pacStoredSrp.Clone();
            foreach (SrpInstruction instruction in storedInstructions)
            {
                if (instruction.Type == 16 && instruction.Flags == 2 && instruction.Data.Length >= 2)
                {
                    falsePositive[instruction.DataOffset] = 0;
                    falsePositive[instruction.DataOffset + 1] = 0;
                }
            }
            Assert(ScriptCodec.HasPacSrpSignature(falsePositive),
                "快速前綴篩選應允許候選進入完整驗證。");
            Assert(!ScriptCodec.LooksLikePacSrp(falsePositive),
                "缺少資源標籤特徵的普通／偽造 BIN 不應通過完整變體驗證。");

            byte[] truncated = pacStoredSrp.Take(pacStoredSrp.Length - 1).ToArray();
            Assert(!ScriptCodec.LooksLikePacSrp(truncated),
                "最後一筆遭截斷的 00_00 候選不應被辨識為有效 SRP。");

            // 建立單筆測試 PAC，驗證 DetectExtension、Extract、Pack 全流程。
            string tempRoot = Path.Combine(Path.GetTempPath(),
                "TmrHiroStudio-00_00-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempRoot);
            try
            {
                string sourcePac = Path.Combine(tempRoot, "source.pac");
                string extractedDirectory = Path.Combine(tempRoot, "extracted");
                string repackedPac = Path.Combine(tempRoot, "repacked.pac");
                byte[] sourcePacBytes = BuildSingleEntryPacV1("00_00", pacStoredSrp);
                File.WriteAllBytes(sourcePac, sourcePacBytes);

                PacCodec.Extract(sourcePac, extractedDirectory);
                string extractedSrp = Path.Combine(extractedDirectory, "00_00.srp");
                string wronglyDetectedBin = Path.Combine(extractedDirectory, "00_00.bin");
                Assert(File.Exists(extractedSrp), "PAC 解包未將 00_00 資源辨識為 .srp。");
                Assert(!File.Exists(wronglyDetectedBin), "00_00 資源不應以 .bin 輸出。");
                AssertBytesEqual(decodedSrp, File.ReadAllBytes(extractedSrp),
                    "PAC 解包輸出的 00_00.srp 與預期 nibble swap 結果不同。");

                File.WriteAllBytes(extractedSrp, rebuiltSrp);
                PacCodec.Pack(extractedDirectory, repackedPac, 0);
                AssertBytesEqual(sourcePacBytes, File.ReadAllBytes(repackedPac),
                    "00_00 資源經 PAC 解包、TXT 回編及 PAC 回封後未能逐位元組還原。");
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); }
                catch { }
            }
        }

        private static void TestCN00_00BinVariantPacRoundTrip()
        {
            string samplePath = FindSamplePath("CN00_00.bin");
            byte[] pacStoredSrp = File.ReadAllBytes(samplePath);

            Assert(pacStoredSrp.Length == 1053, "CN00_00.bin 樣本大小不是預期的 1053 bytes。");
            Assert(BinaryUtil.ReadUInt32(pacStoredSrp, 0) == 60, "CN00_00.bin HeaderCount 不是 60。");
            Assert(ScriptCodec.HasPacSrpSignature(pacStoredSrp.Take(32).ToArray()),
                "CN00_00.bin 的快速前綴未被辨識。");
            Assert(ScriptCodec.HasPacSrpSignature(pacStoredSrp),
                "CN00_00.bin 的快速簽章未被辨識。");
            Assert(ScriptCodec.LooksLikePacSrp(pacStoredSrp),
                "CN00_00.bin 未通過 CP936 完整變體結構驗證。");

            var storedInstructions = ScriptCodec.ReadSrpInstructions(pacStoredSrp);
            Assert(storedInstructions.Count == 60, "CN00_00.bin 實際指令數不是 60。");

            byte[] decodedSrp = ScriptCodec.TransformPacScriptLayer(pacStoredSrp);
            Assert(ScriptCodec.LooksLikePacSrp(decodedSrp),
                "已解包態 CN00_00 SRP 未通過 CP936 變體結構驗證。");

            var decodedInstructions = ScriptCodec.ReadSrpInstructions(decodedSrp);
            Assert(decodedInstructions.Count == storedInstructions.Count,
                "CN00_00.bin nibble swap 前後指令數改變。");
            for (int i = 0; i < storedInstructions.Count; i++)
            {
                SrpInstruction before = storedInstructions[i];
                SrpInstruction after = decodedInstructions[i];
                Assert(before.Type == after.Type && before.Flags == after.Flags,
                    "CN00_00.bin nibble swap 改變了 Type／Flags，指令序號：" + (i + 1));
                Assert(before.Data.Length == after.Data.Length,
                    "CN00_00.bin nibble swap 改變了 Data 長度，指令序號：" + (i + 1));
                for (int j = 0; j < before.Data.Length; j++)
                {
                    byte expected = BinaryUtil.SwapNibbles(before.Data[j]);
                    Assert(after.Data[j] == expected,
                        "CN00_00.bin nibble swap 寫入了非預期 Data，指令／Data offset：" + (i + 1) + "/" + j);
                }
            }

            // 這兩筆文字只能以 CP936／GBK 嚴格往返；CP932 是舊辨識器的錯誤限制。
            string text = ScriptTextCodec.DecompileSrp(decodedSrp, "GBK");
            Assert(text.Contains("Encoding: GBK"), "CN00_00.bin 匯出標頭沒有標示 GBK。");
            Assert(text.Contains("【あずさルート分岐の選択肢までスキップしますか？】"),
                "CN00_00.bin 第一段 CP936 訊息未正確解碼。");
            Assert(text.Contains("【あずさルート】が開放されました。初めからプレイしてみてください。"),
                "CN00_00.bin 第二段 CP936 訊息未正確解碼。");

            byte[] rebuiltSrp = ScriptTextCodec.CompileSrp(text);
            AssertBytesEqual(decodedSrp, rebuiltSrp,
                "CN00_00.bin 未修改 GBK TXT → SRP 未能逐位元組還原已解包資料。");
            AssertBytesEqual(pacStoredSrp, ScriptCodec.TransformPacScriptLayer(rebuiltSrp),
                "CN00_00.bin 未修改 GBK TXT → SRP → PAC 儲存態未能逐位元組還原原始資料。");

            // 建立單筆測試 PAC，確認修正確實影響 PAC → SRP 的副檔名判定及資料轉換。
            string tempRoot = Path.Combine(Path.GetTempPath(),
                "TmrHiroStudio-CN00_00-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempRoot);
            try
            {
                string sourcePac = Path.Combine(tempRoot, "source.pac");
                string extractedDirectory = Path.Combine(tempRoot, "extracted");
                string repackedPac = Path.Combine(tempRoot, "repacked.pac");
                byte[] sourcePacBytes = BuildSingleEntryPacV1("CN00_00", pacStoredSrp);
                File.WriteAllBytes(sourcePac, sourcePacBytes);

                PacCodec.Extract(sourcePac, extractedDirectory);
                string extractedSrp = Path.Combine(extractedDirectory, "CN00_00.srp");
                string wronglyDetectedBin = Path.Combine(extractedDirectory, "CN00_00.bin");
                Assert(File.Exists(extractedSrp), "PAC 解包未將 CN00_00 資源辨識為 .srp。");
                Assert(!File.Exists(wronglyDetectedBin), "CN00_00 資源不應以 .bin 輸出。");
                AssertBytesEqual(decodedSrp, File.ReadAllBytes(extractedSrp),
                    "PAC 解包輸出的 CN00_00.srp 與預期 nibble swap 結果不同。");

                File.WriteAllBytes(extractedSrp, rebuiltSrp);
                PacCodec.Pack(extractedDirectory, repackedPac, 0);
                AssertBytesEqual(sourcePacBytes, File.ReadAllBytes(repackedPac),
                    "CN00_00 資源經 PAC 解包、GBK TXT 回編及 PAC 回封後未能逐位元組還原。");
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); }
                catch { }
            }
        }

        private static string FindSamplePath(string fileName)
        {
            string[] startPaths = { AppDomain.CurrentDomain.BaseDirectory, Environment.CurrentDirectory };
            foreach (string startPath in startPaths)
            {
                DirectoryInfo? directory = new DirectoryInfo(startPath);
                while (directory != null)
                {
                    string candidate = Path.Combine(directory.FullName, "test", fileName);
                    if (File.Exists(candidate))
                        return candidate;
                    directory = directory.Parent;
                }
            }

            throw new FileNotFoundException(
                "找不到回歸樣本 test/" + fileName + "；請保留 Repository 內的原始測試樣本。");
        }

        private static byte[] BuildSingleEntryPacV1(string resourceName, byte[] resourceData)
        {
            byte[] encodedName = BinaryUtil.ShiftJisStrict.GetBytes(resourceName);
            int nameLength = checked(encodedName.Length + 1);
            uint dataOffset = checked((uint)(7 + nameLength + 8));

            using (MemoryStream stream = new MemoryStream())
            using (BinaryWriter writer = new BinaryWriter(stream))
            {
                writer.Write((short)1);
                writer.Write((byte)nameLength);
                writer.Write(dataOffset);
                writer.Write(encodedName);
                writer.Write((byte)0);
                writer.Write((uint)0); // Version 1 resource offset, relative to dataOffset.
                writer.Write(checked((uint)resourceData.Length));
                writer.Write(resourceData);
                return stream.ToArray();
            }
        }

        private static void Assert(bool condition, string message)
        {
            if (!condition) throw new InvalidOperationException(message);
        }

        private static void AssertBytesEqual(byte[] expected, byte[] actual, string message)
        {
            if (expected.Length != actual.Length)
                throw new InvalidOperationException(message + "（長度不同：" + expected.Length + " / " + actual.Length + "）");
            for (int i = 0; i < expected.Length; i++)
            {
                if (expected[i] != actual[i])
                    throw new InvalidOperationException(message + "（offset 0x" + i.ToString("X") +
                        "：預期 0x" + expected[i].ToString("X2") + "，實際 0x" + actual[i].ToString("X2") + "）");
            }
        }
    }
}
