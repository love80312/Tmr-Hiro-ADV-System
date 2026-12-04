using System;
using System.IO;
using System.Linq;
using System.Text;
using TmrHiroStudio.Core;

namespace TmrHiroStudio.Tests
{
    internal static class SrpTextAnnotationTests
    {
        private const string NotePrefix = "# TMRHIRO-NOTE: ";

        public static void RunAll(Action<string, Action> run)
        {
            if (run == null) throw new ArgumentNullException(nameof(run));
            run("Type 16 / Flags 0：純 ASCII 明文化與逐 byte 無損回編", TestPrintableAsciiIdentifierRoundTrip);
            run("Type 16 / Flags 0：非 ASCII／控制 bytes 維持十六進位表示", TestNonPrintableBytesRemainRaw);
            run("SRP opcode 註解不計入指令且匯入時忽略", TestCommentsIgnoredOnImport);
            run("SRP 註解依完整 Type + Flags 判斷，未知 Data 不變", TestAnnotationsUseFullOpcode);
            run("ASCII 標籤不參與 AUTO 編碼判斷", TestAsciiIdentifierDoesNotAffectAutoEncoding);
            run("SRP 註解精簡且緊鄰對應指令", TestAnnotationsAreCompactAndAdjacent);
            run("VAR 編碼錯誤列出所有不同字元且去重", TestVarEncodingErrorsAreDeduplicated);
            run("SRP 編碼錯誤列出所有不同字元且去重", TestSrpEncodingErrorsAreDeduplicated);
        }

        private static void TestPrintableAsciiIdentifierRoundTrip()
        {
            byte[] data = Encoding.ASCII.GetBytes("effect blackout_long");
            byte[] original = BuildSrp(new SrpInstruction[] { NewInstruction(16, 0, data) });
            string text = ScriptTextCodec.DecompileSrp(original, "GBK");

            Assert(text.Contains(NotePrefix + "ASCII 標籤／識別碼"),
                "Type 16 / Flags 0 缺少用途註解。");
            Assert(text.Contains("Data: effect blackout_long"),
                "完全可列印 ASCII 沒有明文化。");

            byte[] rebuilt = ScriptTextCodec.CompileSrp(text);
            AssertBytesEqual(original, rebuilt, "Type 16 / Flags 0 ASCII TXT 回編不一致。");
        }

        private static void TestNonPrintableBytesRemainRaw()
        {
            byte[] data = { 0x01, 0x41, 0x80, 0x5c, 0x00 };
            byte[] original = BuildSrp(new SrpInstruction[] { NewInstruction(16, 0, data) });
            string text = ScriptTextCodec.DecompileSrp(original, "GBK");

            Assert(text.Contains(NotePrefix + "ASCII 標籤／識別碼"),
                "非文字內容仍應保留 opcode 說明註解。");
            Assert(text.Contains("Data: \\x01\\x41\\x80\\x5C\\x00"),
                "含控制／非 ASCII bytes 的資料不得部分明文化。");

            byte[] rebuilt = ScriptTextCodec.CompileSrp(text);
            AssertBytesEqual(original, rebuilt, "Type 16 / Flags 0 二進位 Data 回編不一致。");
        }

        private static void TestCommentsIgnoredOnImport()
        {
            byte[] original = BuildSrp(new SrpInstruction[]
            {
                NewInstruction(16, 0, Encoding.ASCII.GetBytes("OPENING")),
                NewInstruction(0, 0, Encoding.ASCII.GetBytes("Narration")),
                NewInstruction(16, 3, Array.Empty<byte>())
            });
            string text = ScriptTextCodec.DecompileSrp(original, "GBK");
            string withExtraComment = text.Replace(
                "Type: 0\n",
                NotePrefix + "人工補充：此行是說明，不是指令。\nType: 0\n");

            byte[] rebuilt = ScriptTextCodec.CompileSrp(withExtraComment);
            AssertBytesEqual(original, rebuilt,
                "註解行應被忽略，不得改變 HeaderCount、指令數或原始 bytes。");
        }

        private static void TestAsciiIdentifierDoesNotAffectAutoEncoding()
        {
            byte[] message = BinaryUtil.GbkStrict.GetBytes("简体中文文本编码测试");
            byte[] asciiTag = Encoding.ASCII.GetBytes("MAIN_001");
            byte[] messageOnly = BuildSrp(new SrpInstruction[]
            {
                NewInstruction(0, 0, message)
            });
            byte[] messageWithTag = BuildSrp(new SrpInstruction[]
            {
                NewInstruction(0, 0, message),
                NewInstruction(16, 0, asciiTag)
            });

            string first = ScriptTextCodec.DecompileSrp(messageOnly, "AUTO");
            string second = ScriptTextCodec.DecompileSrp(messageWithTag, "AUTO");
            string firstEncoding = first.Split(new[] { '\n' }, StringSplitOptions.None).First(line => line.StartsWith("Encoding: ", StringComparison.Ordinal));
            string secondEncoding = second.Split(new[] { '\n' }, StringSplitOptions.None).First(line => line.StartsWith("Encoding: ", StringComparison.Ordinal));

            Assert(firstEncoding == secondEncoding,
                "新增 ASCII 標籤不可改變原有劇情文字的 AUTO 編碼判斷結果。");
        }

        private static void TestAnnotationsUseFullOpcode()
        {
            byte[] rawUnknown = { 0x00, 0x81, 0x42 };
            byte[] original = BuildSrp(new SrpInstruction[]
            {
                NewInstruction(16, 0, Encoding.ASCII.GetBytes("KYOTU")),
                NewInstruction(16, 3, Array.Empty<byte>()),
                NewInstruction(48, 200, new byte[] { 0x00, 0x00, 0x0f, 0x27, 0x53, 0x45, 0x5f, 0x61 }),
                NewInstruction(2, 3, rawUnknown)
            });
            string text = ScriptTextCodec.DecompileSrp(original, "GBK");

            Assert(text.Contains(NotePrefix + "ASCII 標籤／識別碼"),
                "Type 16 / Flags 0 註解遺失。");
            Assert(!text.Contains(NotePrefix + "ASCII 標籤／識別碼\nType: 16\nFlags: 3"),
                "不可只因 Type 相同，就將 Flags 0 的註解套用到 Flags 3。");
            Assert(text.Contains(NotePrefix + "SE 音效資源識別碼候選"),
                "Type 48 / Flags 200 的樣本註解遺失。");
            Assert(text.Contains("Data: \\x00\\x81\\x42"),
                "未知 opcode Data 必須維持原始十六進位表示。");
            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(text),
                "加入不同 opcode 註解後，TXT 回編未能逐 byte 還原。");
        }

        private static void TestAnnotationsAreCompactAndAdjacent()
        {
            byte[] original = BuildSrp(new SrpInstruction[]
            {
                NewInstruction(0, 0, Encoding.ASCII.GetBytes("Narration")),
                NewInstruction(0, 2, Encoding.ASCII.GetBytes("Protagonist")),
                NewInstruction(16, 0, Encoding.ASCII.GetBytes("MAIN_001"))
            });

            string text = ScriptTextCodec.DecompileSrp(original, "GBK");
            Assert(text.Contains(NotePrefix + "旁白候選\nType: 0\nFlags: 0"),
                "旁白註解必須精簡並緊鄰自己的 Type／Flags。");
            Assert(text.Contains(NotePrefix + "主角台詞候選\nType: 0\nFlags: 2"),
                "主角台詞註解必須精簡並緊鄰自己的 Type／Flags。");
            Assert(text.Contains(NotePrefix + "ASCII 標籤／識別碼\nType: 16\nFlags: 0"),
                "ASCII 標籤註解必須精簡並緊鄰自己的 Type／Flags。");

            foreach (string line in text.Split(new[] { '\n' }, StringSplitOptions.None)
                .Where(line => line.StartsWith(NotePrefix, StringComparison.Ordinal)))
            {
                Assert(!line.Contains("Type ") && !line.Contains("Flags "),
                    "註解不應重複顯示已在下一行列出的 Type／Flags。");
            }

            AssertBytesEqual(original, ScriptTextCodec.CompileSrp(text),
                "精簡註解不得影響 SRP 無損回編。");
        }

        private static void TestVarEncodingErrorsAreDeduplicated()
        {
            const string text =
                "TMRHIRO-VAR-TEXT/3\n" +
                "Encoding: GBK\n" +
                "第一・筆・\n" +
                "第二😀・\n" +
                "[END]\n";

            string message = GetEncodingFailureMessage(() => ScriptTextCodec.CompileVar(text));
            Assert(message.Contains("GBK（CP936）"), "VAR 編碼錯誤沒有標示 GBK／CP936。");
            Assert(message.Contains("\\u30FB　・"), "VAR 編碼錯誤沒有列出 U+30FB 與字形。");
            Assert(message.Contains("\\U0001F600　😀"), "VAR 編碼錯誤沒有列出 U+1F600 與字形。");
            Assert(CountOccurrences(message, "・") == 1,
                "同一個 U+30FB 在同一檔案中必須只列出一次。");
            Assert(CountOccurrences(message, "😀") == 1,
                "同一個 U+1F600 在同一檔案中必須只列出一次。");
        }

        private static void TestSrpEncodingErrorsAreDeduplicated()
        {
            const string text =
                "TMRHIRO-SRP-TEXT/4\n" +
                "Encoding: GBK\n" +
                "HeaderCount: 2\n" +
                "ParsedCount: 2\n\n" +
                "Type: 0\nFlags: 0\nData: ・・\n\n" +
                "Type: 0\nFlags: 0\nData: 😀\n";

            string message = GetEncodingFailureMessage(() => ScriptTextCodec.CompileSrp(text));
            Assert(message.Contains("GBK（CP936）"), "SRP 編碼錯誤沒有標示 GBK／CP936。");
            Assert(message.Contains("\\u30FB　・"), "SRP 編碼錯誤沒有列出 U+30FB 與字形。");
            Assert(message.Contains("\\U0001F600　😀"), "SRP 編碼錯誤沒有列出 U+1F600 與字形。");
            Assert(CountOccurrences(message, "・") == 1,
                "同一個 U+30FB 在整份 SRP TXT 中必須只列出一次。");
            Assert(CountOccurrences(message, "😀") == 1,
                "同一個 U+1F600 在整份 SRP TXT 中必須只列出一次。");
        }

        private static string GetEncodingFailureMessage(Action action)
        {
            try
            {
                action();
            }
            catch (InvalidDataException ex)
            {
                return ex.Message;
            }

            throw new InvalidOperationException("預期回封時因無法編碼字元而失敗。");
        }

        private static int CountOccurrences(string text, string value)
        {
            int count = 0;
            int index = 0;
            while ((index = text.IndexOf(value, index, StringComparison.Ordinal)) >= 0)
            {
                count++;
                index += value.Length;
            }
            return count;
        }

        private static SrpInstruction NewInstruction(short type, short flags, byte[] data)
        {
            return new SrpInstruction { Type = type, Flags = flags, Data = data };
        }

        private static byte[] BuildSrp(SrpInstruction[] instructions)
        {
            using (MemoryStream stream = new MemoryStream())
            using (BinaryWriter writer = new BinaryWriter(stream))
            {
                writer.Write((uint)instructions.Length);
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

        private static void Assert(bool condition, string message)
        {
            if (!condition) throw new InvalidOperationException(message);
        }

        private static void AssertBytesEqual(byte[] expected, byte[] actual, string message)
        {
            if (!expected.SequenceEqual(actual))
                throw new InvalidOperationException(message + "（長度：" + expected.Length + " / " + actual.Length + "）");
        }
    }
}
