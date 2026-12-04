using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using TmrHiroStudio.Core;

namespace TmrHiroStudio
{
    public partial class MainWindow
    {
        private async void SrpBuildFixed_Click(object sender, RoutedEventArgs e)
        {
            await RunOperation("SRP 回封", () => PrepareScriptBuildFixed(srp: true));
        }

        private async void VarBuildFixed_Click(object sender, RoutedEventArgs e)
        {
            await RunOperation("VAR 回封", () => PrepareScriptBuildFixed(srp: false));
        }

        private async void BothBuildFixed_Click(object sender, RoutedEventArgs e)
        {
            await RunOperation("SRP + VAR 一起回封", PrepareCombinedScriptBuildFixed);
        }

        private Action PrepareScriptBuildFixed(bool srp)
        {
            string input = RequirePath(ScriptBuildInput, "腳本文字檔／資料夾");
            string output = RequirePath(ScriptBuildOutput, "腳本輸出資料夾");
            PathHistory.RememberInputPath(input);
            PathHistory.RememberOutputDirectory(output);

            return () =>
            {
                List<string> files = GetScriptTextFilesForBuildFixed(input, srp);
                if (files.Count == 0)
                {
                    throw new InvalidDataException("找不到可辨識的 " + (srp ? "SRP" : "VAR") +
                        " 文字檔。請確認副檔名、格式標頭或舊版 Type／Flags／Data 結構。");
                }

                bool folderMode = Directory.Exists(input);
                string resourceExtension = srp ? ".srp" : ".var";
                using (BatchOutputStager stager = new BatchOutputStager(output))
                {
                    // 逐檔編譯並立即寫入 staging；任何一檔失敗都不會提交部分輸出。
                    foreach (string file in files)
                    {
                        string relative = folderMode
                            ? BinaryUtil.GetRelativePathCompat(input, file)
                            : Path.GetFileName(file);
                        string outputRelative = GetCompiledResourcePath(relative, resourceExtension);
                        byte[] compiled = CompileScriptTextFile(file, relative, srp);
                        stager.WriteAllBytes(outputRelative, compiled);
                        LogLine("TXT → " + (srp ? "SRP" : "VAR") + "（暫存完成）：「" + relative + "」");
                    }

                    stager.Commit();
                }

                LogLine((srp ? "SRP" : "VAR") + " 回封完成：" + files.Count +
                    " 個檔案。既有輸出不會被覆蓋。");
            };
        }

        private Action PrepareCombinedScriptBuildFixed()
        {
            string input = RequirePath(ScriptBuildInput, "SRP／VAR 文字檔資料夾");
            string output = RequirePath(ScriptBuildOutput, "腳本輸出資料夾");
            if (!Directory.Exists(input))
                throw new InvalidOperationException("SRP + VAR 一起回封時，請選擇同時包含 .srp.txt 與 .var.txt 的資料夾。");

            PathHistory.RememberInputPath(input);
            PathHistory.RememberOutputDirectory(output);

            return () =>
            {
                List<string> srpFiles = GetScriptTextFilesForBuildFixed(input, true);
                List<string> varFiles = GetScriptTextFilesForBuildFixed(input, false);
                if (srpFiles.Count == 0 || varFiles.Count == 0)
                {
                    throw new InvalidDataException(
                        "SRP + VAR 一起回封需要同時找到 SRP 與 VAR TXT。" +
                        "目前找到 SRP " + srpFiles.Count + " 個、VAR " + varFiles.Count + " 個。");
                }

                List<Tuple<string, bool>> sources = new List<Tuple<string, bool>>();
                sources.AddRange(srpFiles.Select(file => Tuple.Create(file, true)));
                sources.AddRange(varFiles.Select(file => Tuple.Create(file, false)));

                using (BatchOutputStager stager = new BatchOutputStager(output))
                {
                    // 全部 SRP／VAR 均成功編譯至暫存後，才一次提交。
                    foreach (Tuple<string, bool> source in sources.OrderBy(
                        item => item.Item1, StringComparer.OrdinalIgnoreCase))
                    {
                        string relative = BinaryUtil.GetRelativePathCompat(input, source.Item1);
                        string outputRelative = GetCompiledResourcePath(relative, source.Item2 ? ".srp" : ".var");
                        byte[] compiled = CompileScriptTextFile(source.Item1, relative, source.Item2);
                        stager.WriteAllBytes(outputRelative, compiled);
                        LogLine("TXT → " + (source.Item2 ? "SRP" : "VAR") + "（暫存完成）：「" + relative + "」");
                    }

                    stager.Commit();
                }

                LogLine("SRP + VAR 一起回封完成：SRP " + srpFiles.Count + " 個、VAR " + varFiles.Count +
                    " 個，共 " + (srpFiles.Count + varFiles.Count) + " 個檔案。既有輸出不會被覆蓋。");
            };
        }

        private byte[] CompileScriptTextFile(string file, string relative, bool srp)
        {
            string format = srp ? "SRP" : "VAR";
            LogLine("處理檔案：「" + relative + "」");

            try
            {
                string sourceText = ScriptTextFileCodec.ReadText(file);
                return srp
                    ? ScriptTextCodec.CompileSrp(sourceText)
                    : ScriptTextCodec.CompileVar(sourceText);
            }
            catch (Exception ex)
            {
                LogLine("檔案失敗：「" + relative + "」");
                throw new InvalidDataException(
                    "TXT → " + format + " 回封失敗。\n" +
                    "檔案：「" + relative + "」\n" +
                    ex.Message + "\n" +
                    "本次批次尚未提交；不會自動替換任何字元。",
                    ex);
            }
        }

        private static List<string> GetScriptTextFilesForBuildFixed(string path, bool srp)
        {
            List<string> files = GetScriptTextFilesEnhanced(path, srp);
            if (!Directory.Exists(path))
                return files;

            string expected = srp ? "TMRHIRO-SRP-TEXT/4" : "TMRHIRO-VAR-TEXT/3";
            HashSet<string> seen = new HashSet<string>(files, StringComparer.OrdinalIgnoreCase);
            foreach (string file in Directory.EnumerateFiles(path, "*.txt", SearchOption.AllDirectories))
            {
                if (!seen.Contains(file) && HasAsciiFirstLine(file, expected))
                {
                    files.Add(file);
                    seen.Add(file);
                }
            }

            return files.OrderBy(file => file, StringComparer.OrdinalIgnoreCase).ToList();
        }

        private static bool HasAsciiFirstLine(string path, string expected)
        {
            try
            {
                // 共用 BOM 感知掃描器，支援 UTF-8、UTF-8 BOM、UTF-16 LE／BE BOM。
                using (FileStream stream = File.OpenRead(path))
                    return ScriptTextFileCodec.HasFirstLine(stream, expected);
            }
            catch
            {
                return false;
            }
        }
    }
}
