using System;
using System.IO;
using System.Linq;
using System.Text;
using TmrHiroStudio.Core;

namespace TmrHiroStudio.Tests
{
    internal static class Program
    {
        private static int _passed;

        private static int Main()
        {
            try
            {
                Run("SRP TXT v4 UTF-8 讀取後以 GBK 正確回封", TestSrpV4Utf8Reader);
                Run("VAR TXT v3 UTF-8 讀取", TestVarV3Utf8Reader);
                Run("使用者提供的 GBK 三組 SRP Data 正確解碼", TestUserGbkSamples);
                Run("opcode 0x00150050 訊息正確辨識與往返", TestMessageOpcode);
                Run("opcode 0x00140010 選項前綴與正文往返", TestChoiceOpcode);
                Run("Type 0 旁白依完整 opcode 辨識", TestNarrationOpcode);
                Run("未知 opcode 以原始 bytes 保留", TestUnknownOpcodeRaw);
                Run("無固定 footer 的有效 SRP 可解析", TestNoFooterRequired);
                Run("舊版 SRP TXT 資料夾掃描不要求固定 footer", TestLegacySrpHeaderWithoutFooter);
                Run("TXT 格式標頭掃描支援 UTF-8／UTF-16 BOM", TestFormatHeaderBomScan);
                Run("HeaderCount 不準確時仍保留原值與完整資料", TestMismatchedHeaderCount);
                Run("指令增刪後更新 HeaderCount", TestCountUpdatedWhenStructureChanges);
                Run("PAC 層 nibble swap 只處理 Data 並可逆", TestPacLayerReversible);
                Run("Festival SRP 樣本可辨識、解碼及 PAC 往返", TestFestivalSrpPacRoundTrip);
                Run("SRP 截斷資料拒絕解析", TestTruncatedSrpRejected);
                Run("GBK 無法解碼的 bytes 以 \\xHH 保留", TestInvalidGbkBytesEscaped);
                Run("GBK／CP936 VAR 往返", TestGbkVarRoundTrip);
                Run("CP932 VAR 往返", TestCp932VarRoundTrip);
                Run("UTF-8 VAR 往返", TestUtf8VarRoundTrip);
                Run("RAW VAR 往返", TestRawVarRoundTrip);
                Run("舊版 SRP TXT v3 相容", TestLegacySrpV3);
                Run("舊版 SRP TXT v3 的 Type 2／3 保持二進位規則", TestLegacySrpV3KeepsNonTextRaw);
                Run("舊版 VAR TXT v2 相容", TestLegacyVarV2);
                Srp00BinVariantTests.RunAll(Run);
                StandalonePacStoredSrpBinTests.RunAll(Run);
                SrpTextAnnotationTests.RunAll(Run);
                BatchOutputStagerTests.RunAll(Run);

                Console.WriteLine();
                Console.WriteLine("全部測試通過：" + _passed);
                return 0;
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("測試失敗：" + ex);
                return 1;
            }
        }

        private static void Run(string name, Action action)
        {
            action();
            _passed++;
            Console.WriteLine("[PASS] " + name);
        }

        private static void TestSrpV4Utf8Reader()
        {
            const string chinese = "在迷迷糊糊中、从下面传来一种渐渐扩散的感觉。";
            string txt =
                "TMRHIRO-SRP-TEXT/4\n" +
                "Encoding: GBK\n" +
                "HeaderCount: 1\n" +
                "ParsedCount: 1\n\n" +
                "Type: 0\n" +
                "Flags: 0\n" +
                "Data: " + chinese + "\n";

            // TXT v4 is UTF-8 even though the SRP payload declared in its header is GBK.
            string decoded = ScriptTextFileCodec.Decode(new UTF8Encoding(false).GetBytes(txt));
            Assert(decoded == txt, "SRP TXT v4 沒有以 UTF-8 原樣讀取。");

            byte[] srp = ScriptTextCodec.CompileSrp(decoded);
            var instructions = ScriptCodec.ReadSrpInstructions(srp);
            Assert(instructions.Count == 1, "SRP TXT v4 編譯後的指令數不正確。");
            AssertBytesEqual(BinaryUtil.GbkStrict.GetBytes(chinese), instructions[0].Data,
                "SRP TXT v4 的 GBK 文字沒有依 Encoding 標頭回封。");
        }

        private static void TestVarV3Utf8Reader()
        {
            string txt = "TMRHIRO-VAR-TEXT/3\nEncoding: GBK\n变量文字\n[END]\n";
            string decoded = ScriptTextFileCodec.Decode(new UTF8Encoding(false).GetBytes(txt));
            Assert(decoded == txt, "VAR TXT v3 沒有以 UTF-8 原樣讀取。");
            byte[] var = ScriptTextCodec.CompileVar(decoded);
            Assert(ScriptTextCodec.IsValidVarBinary(var), "VAR TXT v3 編譯後未通過 VAR 結構驗證。");
        }

        private static void TestUserGbkSamples()
        {
            byte[][] samples =
            {
                Hex("D4 DA C3 D4 C3 D4 BA FD BA FD D6 D0 A1 A2 B4 D3 CF C2 C3 E6 B4 AB C0 B4 D2 BB D6 D6 BD A5 BD A5 C0 A9 C9 A2 B5 C4 B8 D0 BE F5 A1 A3"),
                Hex("C4 DC CC FD B5 BD CE A2 C8 F5 B5 C4 BA F4 CE FC C9 F9 BA CD E0 DB E0 CD D2 BB C9 F9 CB AE B5 CE B5 AF BF AA B5 C4 C9 F9 D2 F4 A1 A3"),
                Hex("D7 F7 CE AA D0 D1 C0 B4 B5 C4 C9 F9 D2 F4 A1 A2 D5 E2 D6 D6 C9 F9 D2 F4 D3 D0 D2 BB D6 D6 B2 BB D0 AD B5 F7 B5 C4 B8 D0 BE F5 A1 A3")
            };
            byte[] original = BuildSrp(new[]
            {
                NewInstruction(0, 0, samples[0]),
                NewInstruction(0, 0, samples[1]),
                NewInstruction(0, 0, samples[2])
            }, 3);
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(txt.Contains("在迷迷糊糊中、从下面传来一种渐渐扩散的感觉。"), "第一段 GBK 文字沒有完整解碼。");
            Assert(txt.Contains("能听到微弱的呼吸声和噗嗤一声水滴弹开的声音。"), "第二段 GBK 文字沒有完整解碼。");
            Assert(txt.Contains("作为醒来的声音、这种声音有一种不协调的感觉。"), "第三段 GBK 文字沒有完整解碼。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(txt), "使用者三組 GBK 樣本往返不一致");
            string autoTxt = ScriptTextCodec.DecompileSrp(original, "AUTO");
            Assert(autoTxt.Contains("Encoding: GBK"), "AUTO 未能辨識這三組 GBK 範例。");
        }

        private static void TestMessageOpcode()
        {
            byte[] body = BinaryUtil.GbkStrict.GetBytes("voice001,小明,这是一段测试台词。");
            byte[] original = BuildSrp(new[] { NewInstruction(80, 21, body) });
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(txt.Contains("voice001,小明,这是一段测试台词。"), "0x00150050 訊息沒有被當成文字。");
            Assert(txt.Contains("Type: 80\nFlags: 21"), "訊息 opcode 的 Type／Flags 不正確。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(txt), "訊息指令往返不一致");
        }

        private static void TestChoiceOpcode()
        {
            byte[] bodyText = BinaryUtil.GbkStrict.GetBytes(" d是,YES_LABEL d否,NO_LABEL");
            byte[] body = new byte[] { 0x02, 0x03, 0x04 }.Concat(bodyText).ToArray();
            byte[] original = BuildSrp(new[] { NewInstruction(16, 20, body) });
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(txt.Contains("\\x02\\x03\\x04 d是,YES_LABEL"), "選項 3-byte 前綴沒有保留。");
            Assert(txt.Contains("NO_LABEL"), "選項跳轉標籤沒有保留。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(txt), "選項指令往返不一致");
        }

        private static void TestNarrationOpcode()
        {
            byte[] text = BinaryUtil.GbkStrict.GetBytes("这是旁白文字。");
            byte[] original = BuildSrp(new[] { NewInstruction(0, 7, text) });
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(txt.Contains("这是旁白文字。"), "低 16 位為 0 的旁白 opcode 未辨識。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(txt), "旁白指令往返不一致");
        }

        private static void TestUnknownOpcodeRaw()
        {
            byte[] unknown = { 0x00, 0x81, 0x40, 0xff, 0x10 };
            byte[] original = BuildSrp(new[] { NewInstruction(2, 3, unknown) });
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(txt.Contains("\\x00\\x81\\x40\\xFF\\x10"), "未知指令 Data 沒有以原始 bytes 顯示。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(txt), "未知 opcode bytes 往返不一致");
        }

        private static void TestNoFooterRequired()
        {
            byte[] original = BuildSrp(new[]
            {
                NewInstruction(0, 0, BinaryUtil.ShiftJisStrict.GetBytes("footer not required"))
            });
            Assert(ScriptCodec.ReadSrpInstructions(original).Count == 1, "沒有 Type 16／Flags 3 footer 的 SRP 不應被拒絕。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(ScriptTextCodec.DecompileSrp(original, "CP932")),
                "無 footer SRP 往返不一致");
        }

        private static void TestLegacySrpHeaderWithoutFooter()
        {
            Assert(ScriptTextFileCodec.HasLegacySrpHeader("Type: 0", "Flags: 0", "Data: 第一筆"),
                "無固定 footer 的舊版 SRP TXT 應能通過初始結構辨識。");
            Assert(!ScriptTextFileCodec.HasLegacySrpHeader("Type: x", "Flags: 0", "Data: 第一筆"),
                "Type 欄位不是有效整數時不應辨識為舊版 SRP TXT。");
            Assert(!ScriptTextFileCodec.HasLegacySrpHeader("Type: 0", "Flags: 0", "Other: 第一筆"),
                "缺少 Data 欄位時不應辨識為舊版 SRP TXT。");
        }

        private static void TestFormatHeaderBomScan()
        {
            const string header = "TMRHIRO-SRP-TEXT/4";
            AssertFormatHeaderScan(new UTF8Encoding(false, true), header, "UTF-8 無 BOM");
            AssertFormatHeaderScan(new UTF8Encoding(true, true), header, "UTF-8 BOM");
            AssertFormatHeaderScan(new UnicodeEncoding(false, true, true), header, "UTF-16 LE BOM");
            AssertFormatHeaderScan(new UnicodeEncoding(true, true, true), header, "UTF-16 BE BOM");

            using (MemoryStream stream = new MemoryStream(
                Encoding.ASCII.GetBytes("NOT-A-TMRHIRO-FILE" + Environment.NewLine)))
            {
                Assert(!ScriptTextFileCodec.HasFirstLine(stream, header),
                    "不相符的標頭不可被辨識為 SRP TXT v4。");
            }
        }

        private static void AssertFormatHeaderScan(Encoding encoding, string header, string label)
        {
            byte[] bytes = encoding.GetPreamble()
                .Concat(encoding.GetBytes(header + Environment.NewLine +
                    "Encoding: GBK" + Environment.NewLine))
                .ToArray();

            using (MemoryStream stream = new MemoryStream(bytes))
                Assert(ScriptTextFileCodec.HasFirstLine(stream, header), label + " 標頭掃描失敗。");

            Assert(ScriptTextFileCodec.Decode(bytes).StartsWith(header, StringComparison.Ordinal),
                label + " 標頭的實際 TXT 解碼路徑不一致。");
        }

        private static void TestMismatchedHeaderCount()
        {
            byte[] original = BuildSrp(new[]
            {
                NewInstruction(0, 0, BinaryUtil.GbkStrict.GetBytes("第一筆")),
                NewInstruction(0, 0, BinaryUtil.GbkStrict.GetBytes("第二筆"))
            }, 99);
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(txt.Contains("HeaderCount: 99"), "匯出沒有保存不準確的原始 HeaderCount。");
            Assert(txt.Contains("ParsedCount: 2"), "匯出實際指令數不正確。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(txt), "原始 HeaderCount 不準確時往返不一致");
        }

        private static void TestCountUpdatedWhenStructureChanges()
        {
            byte[] original = BuildSrp(new[]
            {
                NewInstruction(0, 0, BinaryUtil.GbkStrict.GetBytes("第一筆")),
                NewInstruction(0, 0, BinaryUtil.GbkStrict.GetBytes("第二筆"))
            }, 2);
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            int marker = txt.IndexOf("Type: 0\nFlags: 0\nData: 第二筆", StringComparison.Ordinal);
            Assert(marker >= 0, "找不到預期的第二筆指令。");
            int end = txt.IndexOf("\n\n", marker, StringComparison.Ordinal);
            if (end < 0) end = txt.Length;
            else end += 2;
            txt = txt.Remove(marker, end - marker);
            byte[] rebuilt = ScriptTextCodec.CompileSrp(txt);
            Assert(BinaryUtil.ReadUInt32(rebuilt, 0) == 1, "刪除指令後 HeaderCount 沒有更新。");
            Assert(ScriptCodec.ReadSrpInstructions(rebuilt).Count == 1, "刪除指令後 SRP 實際指令數不正確。");
        }

        private static void TestPacLayerReversible()
        {
            byte[] original = BuildSrp(new[]
            {
                NewInstruction(80, 20, new byte[] { 0x12, 0x34 }),
                NewInstruction(0, 0, BinaryUtil.GbkStrict.GetBytes("PAC storage layer")),
                NewInstruction(16, 3, Array.Empty<byte>())
            });
            Assert(ScriptCodec.HasPacSrpSignature(original), "合成 PAC SRP 缺少上游標記。");
            byte[] stored = ScriptCodec.TransformPacScriptLayer(original);
            Assert(!stored.SequenceEqual(original), "PAC 層 nibble swap 沒有改變 Data。");
            Assert(original.Take(10).SequenceEqual(stored.Take(10)), "PAC 層轉換不應修改 count、length、Type 或 Flags。");
            Assert(stored[10] == 0x21 && stored[11] == 0x43, "首筆識別指令的 Data 也必須依規則交換 nibble。");
            byte[] restored = ScriptCodec.TransformPacScriptLayer(stored);
            AssertBytesEqual(original, restored, "PAC 層 nibble swap 兩次後未還原。");
        }

        private static void TestFestivalSrpPacRoundTrip()
        {
            string samplePath = FindFestivalSamplePath();
            byte[] pacStoredSrp = File.ReadAllBytes(samplePath);

            Assert(ScriptCodec.HasPacSrpSignature(pacStoredSrp),
                "Festival SRP 的 FES_START 起始標記未被快速辨識。");
            Assert(ScriptCodec.HasFestivalSrpSignature(pacStoredSrp),
                "Festival SRP 完整結構驗證失敗。");

            var storedInstructions = ScriptCodec.ReadSrpInstructions(pacStoredSrp);
            Assert(storedInstructions.Count == 533, "Festival SRP 實際指令數不是 533。");
            Assert(BinaryUtil.ReadUInt32(pacStoredSrp, 0) == 533, "Festival SRP HeaderCount 不是 533。");
            Assert(storedInstructions[0].Type == 16 && storedInstructions[0].Flags == 0 &&
                   storedInstructions[0].Data.Length == 9, "Festival SRP 起始指令結構不正確。");

            byte[] decodedSrp = ScriptCodec.TransformPacScriptLayer(pacStoredSrp);
            var decodedInstructions = ScriptCodec.ReadSrpInstructions(decodedSrp);
            Assert(Encoding.ASCII.GetString(decodedInstructions[0].Data) == "FES_START",
                "Festival SRP 第一筆 Data 沒有還原成 FES_START。");
            Assert(ScriptCodec.HasFestivalSrpSignature(decodedSrp),
                "已解包態 Festival SRP 未通過完整格式辨識。");
            SrpInstruction footer = decodedInstructions[decodedInstructions.Count - 1];
            Assert(footer.Type == 16 && footer.Flags == 3 && footer.Data.Length == 0,
                "Festival SRP 結尾指令不符合預期。");
            byte[] invalidFooter = (byte[])decodedSrp.Clone();
            invalidFooter[footer.RecordOffset + 4] = 2; // Type 16／Flags 2 不可冒充 Festival footer。
            Assert(!ScriptCodec.LooksLikePacSrp(invalidFooter),
                "Festival SRP 缺少預期 footer 時不應被辨識為此變體。");

            string text = ScriptTextCodec.DecompileSrp(decodedSrp, "GBK");
            Assert(text.Contains("Encoding: GBK"), "Festival SRP 未依指定 GBK 編碼匯出。");
            Assert(text.Contains("行动选择"), "Festival SRP 的 GBK 訊息沒有正確解碼。");
            byte[] rebuiltSrp = ScriptTextCodec.CompileSrp(text);
            AssertBytesEqual(decodedSrp, rebuiltSrp, "Festival SRP TXT 回編未能逐位元組還原已解包 SRP。");

            string tempRoot = Path.Combine(Path.GetTempPath(),
                "TmrHiroStudio-Festival-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempRoot);
            try
            {
                string sourcePac = Path.Combine(tempRoot, "source.pac");
                string extractedDirectory = Path.Combine(tempRoot, "extracted");
                string repackedPac = Path.Combine(tempRoot, "repacked.pac");
                byte[] sourcePacBytes = BuildSingleEntryPacV1("90_06_Festival", pacStoredSrp);
                File.WriteAllBytes(sourcePac, sourcePacBytes);

                // End-to-end：PAC 解包應命名為 .srp，並只在解包階段還原 nibble。
                PacCodec.Extract(sourcePac, extractedDirectory);
                string extractedSrp = Path.Combine(extractedDirectory, "90_06_Festival.srp");
                Assert(File.Exists(extractedSrp), "PAC 解包未將 Festival 資源辨識為 .srp。");
                Assert(!File.Exists(Path.Combine(extractedDirectory, "90_06_Festival.bin")),
                    "Festival SRP 不應以 .bin 輸出。");
                AssertBytesEqual(decodedSrp, File.ReadAllBytes(extractedSrp),
                    "PAC 解包後的 Festival SRP 位元組不正確。");

                // 將回編結果放回解包資料夾，再由 manifest 驅動 PAC 回封。
                File.WriteAllBytes(extractedSrp, rebuiltSrp);
                PacCodec.Pack(extractedDirectory, repackedPac, 0);
                AssertBytesEqual(sourcePacBytes, File.ReadAllBytes(repackedPac),
                    "Festival SRP 經 PAC 解包、TXT 回編及 PAC 回封後未能逐位元組還原。");
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); }
                catch { }
            }

            // 直接對 PAC 儲存態再轉換一次，必須回到完全相同的原始資料。
            AssertBytesEqual(pacStoredSrp, ScriptCodec.TransformPacScriptLayer(decodedSrp),
                "Festival SRP 的 PAC nibble swap 往返不一致。");
        }

        private static string FindFestivalSamplePath()
        {
            string[] startPaths = { AppDomain.CurrentDomain.BaseDirectory, Environment.CurrentDirectory };
            foreach (string startPath in startPaths)
            {
                DirectoryInfo? directory = new DirectoryInfo(startPath);
                while (directory != null)
                {
                    string candidate = Path.Combine(directory.FullName, "test", "90_06_Festival.bin");
                    if (File.Exists(candidate))
                        return candidate;
                    directory = directory.Parent;
                }
            }

            throw new FileNotFoundException(
                "找不到真實回歸樣本 test/90_06_Festival.bin；請保留 Repository 內的 test 樣本資料夾。");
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

        private static void TestTruncatedSrpRejected()
        {
            byte[] valid = BuildSrp(new[] { NewInstruction(0, 0, new byte[] { 0x41, 0x42 }) });
            byte[] truncated = valid.Take(valid.Length - 1).ToArray();
            bool rejected = false;
            try { ScriptCodec.ReadSrpInstructions(truncated); }
            catch (InvalidDataException) { rejected = true; }
            Assert(rejected, "截斷 SRP 不應通過結構驗證。");
        }

        private static void TestInvalidGbkBytesEscaped()
        {
            byte[] original = BuildSrp(new[] { NewInstruction(0, 0, new byte[] { 0xff, 0x41, 0x42 }) });
            string txt = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(txt.Contains("\\xFFAB"), "無效 GBK 位元組未以 \\xHH 保存。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(txt), "無效 GBK bytes 往返不一致");
        }

        private static void TestGbkVarRoundTrip()
        {
            byte[] original = BuildVar(new[]
            {
                BinaryUtil.GbkStrict.GetBytes("简体中文变量"),
                BinaryUtil.GbkStrict.GetBytes("第二行"),
                Encoding.ASCII.GetBytes("[END]")
            });
            string txt = ScriptTextCodec.DecompileVar(original, "GBK");
            Assert(txt.Contains("简体中文变量"), "GBK VAR 文字沒有顯示。");
            AssertBytesEqual(original, ScriptTextCodec.CompileVar(txt), "GBK VAR 往返不一致");
        }

        private static void TestCp932VarRoundTrip()
        {
            byte[] original = BuildVar(new[]
            {
                BinaryUtil.ShiftJisStrict.GetBytes("日本語 VAR の確認"),
                Encoding.ASCII.GetBytes("[END]")
            });
            AssertBytesEqual(original, ScriptTextCodec.CompileVar(ScriptTextCodec.DecompileVar(original, "CP932")),
                "CP932 VAR 往返不一致");
        }

        private static void TestUtf8VarRoundTrip()
        {
            byte[] original = BuildVar(new[]
            {
                BinaryUtil.Utf8Strict.GetBytes("UTF-8 VAR 測試"),
                Encoding.ASCII.GetBytes("[END]")
            });
            AssertBytesEqual(original, ScriptTextCodec.CompileVar(ScriptTextCodec.DecompileVar(original, "UTF8")),
                "UTF-8 VAR 往返不一致");
        }

        private static void TestRawVarRoundTrip()
        {
            byte[] original = BuildVar(new[]
            {
                new byte[] { 0xff, 0x00, 0x81 },
                Encoding.ASCII.GetBytes("[END]")
            });
            AssertBytesEqual(original, ScriptTextCodec.CompileVar(ScriptTextCodec.DecompileVar(original, "RAW")),
                "RAW VAR 往返不一致");
        }

        private static void TestLegacySrpV3()
        {
            byte[] source = BuildSrp(new[]
            {
                NewInstruction(0, 0, BinaryUtil.GbkStrict.GetBytes("舊格式旁白相容")),
                NewInstruction(1, 2, BinaryUtil.GbkStrict.GetBytes("舊格式選項相容")),
                NewInstruction(16, 3, Array.Empty<byte>())
            });
            string legacy =
                "TMRHIRO-SRP-TEXT/3\n" +
                "Encoding: GBK\n" +
                "Transform: NONE\n" +
                "HeaderCount: 3\n" +
                "ParsedCount: 3\n\n" +
                "Type: 0\nFlags: 0\nData: 舊格式旁白相容\n\n" +
                "Type: 1\nFlags: 2\nData: 舊格式選項相容\n\n" +
                "Type: 16\nFlags: 3\nData: \n";
            Assert(legacy.Contains("舊格式選項相容"), "舊版 TXT v3 測試資料未包含 Type 1 文字。");
            AssertBytesEqual(source, ScriptTextCodec.CompileSrp(legacy), "舊版 SRP TXT v3 不相容");
        }

        private static void TestLegacySrpV3KeepsNonTextRaw()
        {
            string legacy =
                "TMRHIRO-SRP-TEXT/3\n" +
                "Encoding: GBK\n" +
                "Transform: NONE\n" +
                "HeaderCount: 1\n" +
                "ParsedCount: 1\n\n" +
                "Type: 2\n" +
                "Flags: 3\n" +
                "Data: 這段舊格式二進位欄位不可當成一般文字\n";

            bool rejected = false;
            try { ScriptTextCodec.CompileSrp(legacy); }
            catch (InvalidDataException) { rejected = true; }
            Assert(rejected, "舊版 v3 的 Type 2 Data 應要求 \\xHH，不能被當作文字重新編碼。");
        }

        private static void TestLegacyVarV2()
        {
            byte[] original = BuildVar(new[]
            {
                BinaryUtil.ShiftJisStrict.GetBytes("舊版 VAR 標頭"),
                Encoding.ASCII.GetBytes("[END]")
            });
            string v3 = ScriptTextCodec.DecompileVar(original, "CP932");
            string v2 = v3.Replace("TMRHIRO-VAR-TEXT/3", "TMRHIRO-VAR-TEXT/2");
            AssertBytesEqual(original, ScriptTextCodec.CompileVar(v2), "舊版 VAR TXT v2 不相容");
        }

        private static SrpInstruction NewInstruction(short type, short flags, byte[] data)
        {
            return new SrpInstruction { Type = type, Flags = flags, Data = data };
        }

        private static byte[] BuildSrp(SrpInstruction[] instructions, uint? headerCount = null)
        {
            using (MemoryStream stream = new MemoryStream())
            using (BinaryWriter writer = new BinaryWriter(stream))
            {
                writer.Write(headerCount ?? (uint)instructions.Length);
                foreach (SrpInstruction instruction in instructions)
                {
                    writer.Write((ushort)(4 + instruction.Data.Length));
                    writer.Write(instruction.Type);
                    writer.Write(instruction.Flags);
                    writer.Write(instruction.Data);
                }
                return stream.ToArray();
            }
        }

        private static byte[] BuildVar(byte[][] values)
        {
            using (MemoryStream stream = new MemoryStream())
            using (BinaryWriter writer = new BinaryWriter(stream))
            {
                foreach (byte[] value in values)
                {
                    writer.Write((ushort)value.Length);
                    writer.Write(value);
                }
                return stream.ToArray();
            }
        }

        private static byte[] Hex(string value)
        {
            string[] parts = value.Split(new[] { ' ', '\t', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
            return parts.Select(part => Convert.ToByte(part, 16)).ToArray();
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
