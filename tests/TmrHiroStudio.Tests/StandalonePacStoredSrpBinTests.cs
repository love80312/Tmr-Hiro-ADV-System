using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using TmrHiroStudio.Core;

namespace TmrHiroStudio.Tests
{
    /// <summary>
    /// Regression tests for direct PAC-stored SRP .bin -> UTF-8 TXT export.
    /// Uses repository fixtures for the Japanese, Simplified Chinese and Festival variants.
    /// </summary>
    internal static class StandalonePacStoredSrpBinTests
    {
        public static void RunAll(Action<string, Action> run)
        {
            if (run == null) throw new ArgumentNullException(nameof(run));

            run("獨立 BIN → TXT：00_00 日文 CP932 無損往返", TestJapaneseBinTextRoundTrip);
            run("獨立 BIN → TXT：CN00_00 簡中 GBK 無損往返", TestChineseBinTextRoundTrip);
            run("獨立 BIN → TXT：Festival 變體無損往返", TestFestivalBinTextRoundTrip);
            run("獨立 BIN：無效、截斷及不存在檔案拒絕辨識", TestInvalidAndTruncatedBinsRejected);
            run("獨立 BIN：單檔與遞迴資料夾匯出篩選", TestGuiFileSelectionRules);
        }

        private static void TestJapaneseBinTextRoundTrip()
        {
            TestBinTextRoundTrip("00_00.bin", "CP932", 60,
                "【あずさルート分岐の選択肢までスキップしますか？】");
        }

        private static void TestChineseBinTextRoundTrip()
        {
            TestBinTextRoundTrip("CN00_00.bin", "GBK", 60,
                "Encoding: GBK");
        }

        private static void TestFestivalBinTextRoundTrip()
        {
            TestBinTextRoundTrip("90_06_Festival.bin", "GBK", 533,
                "行动选择");
        }

        private static void TestBinTextRoundTrip(
            string fileName,
            string encoding,
            int expectedInstructionCount,
            string expectedText)
        {
            string samplePath = FindSamplePath(fileName);
            byte[] pacStored = File.ReadAllBytes(samplePath);

            Assert(StandalonePacStoredSrpBin.IsSupported(pacStored),
                fileName + " 未通過受控 PAC-SRP BIN 簽章。");
            Assert(StandalonePacStoredSrpBin.IsSupportedFile(samplePath),
                fileName + " 的實體檔案驗證失敗。");
            Assert(StandalonePacStoredSrpBin.TryDecode(pacStored, out byte[] decodedSrp),
                fileName + " 無法由 PAC 儲存態還原成 SRP。");

            byte[] expectedDecoded = ScriptCodec.TransformPacScriptLayer(pacStored);
            AssertBytesEqual(expectedDecoded, decodedSrp,
                fileName + " 的 BIN 解碼結果與 PAC Data nibble 還原結果不同。");

            // PAC nibble swap 只作用於每筆 Data；HeaderCount、Length、Type、Flags 必須不變。
            Assert(pacStored.Take(4).SequenceEqual(decodedSrp.Take(4)),
                fileName + " 的 HeaderCount 被改動。");
            var storedInstructions = ScriptCodec.ReadSrpInstructions(pacStored);
            var decodedInstructions = ScriptCodec.ReadSrpInstructions(decodedSrp);
            Assert(storedInstructions.Count == expectedInstructionCount,
                fileName + " 的原始指令數不符合預期。");
            Assert(decodedInstructions.Count == storedInstructions.Count,
                fileName + " 解碼前後指令數不同。");

            for (int i = 0; i < storedInstructions.Count; i++)
            {
                SrpInstruction before = storedInstructions[i];
                SrpInstruction after = decodedInstructions[i];
                Assert(before.Type == after.Type && before.Flags == after.Flags,
                    fileName + " 解碼改動 Type／Flags，指令序號：" + (i + 1));
                Assert(before.Data.Length == after.Data.Length,
                    fileName + " 解碼改動 Data 長度，指令序號：" + (i + 1));
                for (int j = 0; j < before.Data.Length; j++)
                {
                    Assert(after.Data[j] == BinaryUtil.SwapNibbles(before.Data[j]),
                        fileName + " Data nibble 還原錯誤，指令／Data offset：" + (i + 1) + "/" + j);
                }
            }

            // 對應 GUI 的實際文字路徑：SRP -> 指定編碼解碼 -> UTF-8（無 BOM）TXT。
            string text = ScriptTextCodec.DecompileSrp(decodedSrp, encoding);
            Assert(text.StartsWith("TMRHIRO-SRP-TEXT/4", StringComparison.Ordinal),
                fileName + " 匯出的 TXT 標頭版本不正確。");
            Assert(text.Contains(expectedText),
                fileName + " 匯出的 TXT 未包含預期文字／編碼標記。");

            string outputName = Path.ChangeExtension(fileName, ".srp.txt");
            Assert(string.Equals(outputName, Path.GetFileNameWithoutExtension(fileName) + ".srp.txt",
                StringComparison.OrdinalIgnoreCase),
                fileName + " 的輸出檔名不是 .srp.txt。");

            string tempRoot = Path.Combine(Path.GetTempPath(),
                "TmrHiroStudio-StandaloneBin-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempRoot);
            try
            {
                string outputPath = Path.Combine(tempRoot, outputName);
                byte[] utf8Text = new UTF8Encoding(false).GetBytes(text);
                File.WriteAllBytes(outputPath, utf8Text);

                Assert(File.Exists(outputPath), fileName + " 沒有建立預期的 TXT 檔案。");
                Assert(!HasUtf8Bom(File.ReadAllBytes(outputPath)),
                    fileName + " 的 TXT 不應包含 UTF-8 BOM。");

                string readBackText = ScriptTextFileCodec.Decode(File.ReadAllBytes(outputPath));
                Assert(readBackText == text,
                    fileName + " 的 UTF-8 TXT 重新讀取後內容發生變化。");
                byte[] rebuiltSrp = ScriptTextCodec.CompileSrp(readBackText);
                AssertBytesEqual(decodedSrp, rebuiltSrp,
                    fileName + " 未修改 TXT -> SRP 未能逐位元組還原解包後資料。");
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); }
                catch { }
            }
        }

        private static void TestInvalidAndTruncatedBinsRejected()
        {
            Assert(!StandalonePacStoredSrpBin.IsSupported(null!),
                "null 不應通過 BIN 驗證。");
            Assert(!StandalonePacStoredSrpBin.IsSupported(Array.Empty<byte>()),
                "空 BIN 不應通過驗證。");
            Assert(!StandalonePacStoredSrpBin.IsSupported(new byte[9]),
                "短於最小長度的 BIN 不應通過驗證。");
            Assert(!StandalonePacStoredSrpBin.IsSupported(new byte[32]),
                "沒有 SRP 簽章的普通 BIN 不應通過驗證。");

            string samplePath = FindSamplePath("00_00.bin");
            byte[] valid = File.ReadAllBytes(samplePath);
            byte[] truncated = valid.Take(valid.Length - 1).ToArray();
            Assert(!StandalonePacStoredSrpBin.IsSupported(truncated),
                "被截斷的 00_00 BIN 不應通過完整結構驗證。");
            Assert(!StandalonePacStoredSrpBin.TryDecode(truncated, out byte[] rejectedOutput),
                "被截斷的 00_00 BIN 不應解碼成功。");
            Assert(rejectedOutput.Length == 0,
                "BIN 解碼失敗時輸出應維持空陣列。");

            string tempRoot = Path.Combine(Path.GetTempPath(),
                "TmrHiroStudio-InvalidBin-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(tempRoot);
            try
            {
                string invalidPath = Path.Combine(tempRoot, "invalid.bin");
                string shortPath = Path.Combine(tempRoot, "short.bin");
                File.WriteAllBytes(invalidPath, new byte[32]);
                File.WriteAllBytes(shortPath, new byte[9]);

                Assert(!StandalonePacStoredSrpBin.IsSupportedFile(invalidPath),
                    "不含 SRP 簽章的實體 BIN 不應被接受。");
                Assert(!StandalonePacStoredSrpBin.IsSupportedFile(shortPath),
                    "過短的實體 BIN 不應被接受。");
                Assert(!StandalonePacStoredSrpBin.IsSupportedFile(Path.Combine(tempRoot, "missing.bin")),
                    "不存在的 BIN 檔案不應被接受。");
                Assert(!StandalonePacStoredSrpBin.IsSupportedFile(tempRoot),
                    "資料夾路徑不應被當作 BIN 檔案接受。");
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); }
                catch { }
            }
        }

        private static void TestGuiFileSelectionRules()
        {
            string samplePath = FindSamplePath("00_00.bin");
            byte[] pacStored = File.ReadAllBytes(samplePath);
            byte[] decodedSrp;
            Assert(StandalonePacStoredSrpBin.TryDecode(pacStored, out decodedSrp),
                "建立 GUI 篩選測試資料時，無法解碼有效 BIN。");

            string tempRoot = Path.Combine(Path.GetTempPath(),
                "TmrHiroStudio-BinSelection-" + Guid.NewGuid().ToString("N"));
            string nested = Path.Combine(tempRoot, "nested");
            Directory.CreateDirectory(nested);
            try
            {
                string validBin = Path.Combine(tempRoot, "valid.bin");
                string nestedBin = Path.Combine(nested, "nested-valid.bin");
                string srpFile = Path.Combine(tempRoot, "script.srp");
                string varFile = Path.Combine(tempRoot, "variables.var");
                string invalidBin = Path.Combine(tempRoot, "invalid.bin");
                File.WriteAllBytes(validBin, pacStored);
                File.WriteAllBytes(nestedBin, pacStored);
                File.WriteAllBytes(srpFile, decodedSrp);
                File.WriteAllBytes(varFile, new byte[] { 0x01, 0x02 });
                File.WriteAllBytes(invalidBin, new byte[32]);

                List<string> oneBin = InvokeGetScriptBinaryFiles(validBin, true, false);
                Assert(oneBin.Count == 1 && string.Equals(oneBin[0], validBin, StringComparison.OrdinalIgnoreCase),
                    "單檔 SRP → TXT 模式未接受有效 BIN。");

                List<string> oneBinCombined = InvokeGetScriptBinaryFiles(validBin, false, true);
                Assert(oneBinCombined.Count == 1 && string.Equals(oneBinCombined[0], validBin, StringComparison.OrdinalIgnoreCase),
                    "單檔 SRP + VAR → TXT 模式未接受有效 BIN。");

                AssertThrowsInvalidData(
                    () => InvokeGetScriptBinaryFiles(validBin, false, false),
                    "VAR → TXT 單檔模式不應接受 BIN。");
                AssertThrowsInvalidData(
                    () => InvokeGetScriptBinaryFiles(invalidBin, true, false),
                    "SRP → TXT 單檔模式不應接受無效 BIN。");
                AssertThrowsInvalidData(
                    () => InvokeGetScriptBinaryFiles(invalidBin, false, true),
                    "SRP + VAR → TXT 單檔模式不應接受無效 BIN。");

                List<string> srpFolder = InvokeGetScriptBinaryFiles(tempRoot, true, false);
                Assert(srpFolder.Count == 3,
                    "SRP → TXT 資料夾模式應包含兩個有效 BIN 與一個 SRP，且排除 VAR／無效 BIN。");
                Assert(srpFolder.Any(path => string.Equals(path, validBin, StringComparison.OrdinalIgnoreCase)) &&
                       srpFolder.Any(path => string.Equals(path, nestedBin, StringComparison.OrdinalIgnoreCase)) &&
                       srpFolder.Any(path => string.Equals(path, srpFile, StringComparison.OrdinalIgnoreCase)),
                    "SRP → TXT 遞迴掃描漏掉有效 BIN／SRP。");
                Assert(!srpFolder.Any(path => string.Equals(path, invalidBin, StringComparison.OrdinalIgnoreCase)) &&
                       !srpFolder.Any(path => string.Equals(path, varFile, StringComparison.OrdinalIgnoreCase)),
                    "SRP → TXT 遞迴掃描不應收錄無效 BIN 或 VAR。");

                List<string> bothFolder = InvokeGetScriptBinaryFiles(tempRoot, false, true);
                Assert(bothFolder.Count == 4,
                    "SRP + VAR → TXT 資料夾模式應包含兩個有效 BIN、一個 SRP 與一個 VAR。");
                Assert(bothFolder.Any(path => string.Equals(path, varFile, StringComparison.OrdinalIgnoreCase)),
                    "SRP + VAR → TXT 資料夾模式漏掉 VAR。");
                Assert(!bothFolder.Any(path => string.Equals(path, invalidBin, StringComparison.OrdinalIgnoreCase)),
                    "SRP + VAR → TXT 遞迴掃描不應收錄無效 BIN。");

                List<string> varFolder = InvokeGetScriptBinaryFiles(tempRoot, false, false);
                Assert(varFolder.Count == 1 &&
                       string.Equals(varFolder[0], varFile, StringComparison.OrdinalIgnoreCase),
                    "VAR → TXT 資料夾模式只能收錄 VAR，不應收錄 BIN／SRP。");
            }
            finally
            {
                try { if (Directory.Exists(tempRoot)) Directory.Delete(tempRoot, true); }
                catch { }
            }
        }

        private static List<string> InvokeGetScriptBinaryFiles(string path, bool srpOnly, bool both)
        {
            MethodInfo method = typeof(TmrHiroStudio.MainWindow).GetMethod(
                "GetScriptBinaryFiles", BindingFlags.NonPublic | BindingFlags.Static);
            if (method == null)
                throw new InvalidOperationException("找不到 MainWindow.GetScriptBinaryFiles；GUI 篩選測試無法執行。");

            try
            {
                object? result = method.Invoke(null, new object[] { path, srpOnly, both });
                if (result is List<string> files)
                    return files;
                throw new InvalidOperationException("GetScriptBinaryFiles 回傳型別不是 List<string>。");
            }
            catch (TargetInvocationException ex)
            {
                if (ex.InnerException != null)
                    throw ex.InnerException;
                throw;
            }
        }

        private static void AssertThrowsInvalidData(Action action, string message)
        {
            bool rejected = false;
            try
            {
                action();
            }
            catch (InvalidDataException)
            {
                rejected = true;
            }
            catch (TargetInvocationException ex) when (ex.InnerException is InvalidDataException)
            {
                rejected = true;
            }

            Assert(rejected, message);
        }

        private static bool HasUtf8Bom(byte[] data)
        {
            return data != null && data.Length >= 3 &&
                   data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF;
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
