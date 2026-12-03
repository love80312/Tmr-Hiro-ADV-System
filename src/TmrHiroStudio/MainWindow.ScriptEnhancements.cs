using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows;
using TmrHiroStudio.Core;

namespace TmrHiroStudio
{
    public partial class MainWindow
    {
        private async void SrpExportMapped_Click(object sender, RoutedEventArgs e)
        {
            await RunOperation("SRP 匯出", () => PrepareScriptExport(srpOnly: true, both: false));
        }

        private async void VarExportMapped_Click(object sender, RoutedEventArgs e)
        {
            await RunOperation("VAR 匯出", () => PrepareScriptExport(srpOnly: false, both: false));
        }

        private async void BothExport_Click(object sender, RoutedEventArgs e)
        {
            await RunOperation("SRP + VAR 批次匯出", () => PrepareScriptExport(srpOnly: false, both: true));
        }

        private Action PrepareScriptExport(bool srpOnly, bool both)
        {
            string input = RequirePath(ScriptExportInput, "SRP／VAR 檔案／資料夾");
            string output = RequirePath(ScriptExportOutput, "文字輸出資料夾");
            PathHistory.RememberInputPath(input);
            PathHistory.RememberOutputDirectory(output);

            return () =>
            {
                List<string> files = GetScriptBinaryFiles(input, srpOnly, both);
                if (files.Count == 0)
                {
                    throw new InvalidDataException(both
                        ? "指定位置中找不到 .srp、.var 或符合受控 SRP 簽章的 .bin 檔案。"
                        : "找不到 " + (srpOnly ? ".srp 或符合受控 SRP 簽章的 .bin" : ".var") + " 檔案。");
                }

                bool folderMode = Directory.Exists(input);
                using (BatchOutputStager stager = new BatchOutputStager(output))
                {
                    // 每次只解碼一個來源並立即寫入磁碟暫存，不累積整批 TXT bytes。
                    foreach (string file in files)
                    {
                        string extension = Path.GetExtension(file);
                        bool isStandaloneBin = string.Equals(extension, ".bin", StringComparison.OrdinalIgnoreCase);
                        bool isSrp = string.Equals(extension, ".srp", StringComparison.OrdinalIgnoreCase) || isStandaloneBin;
                        string relative = folderMode
                            ? BinaryUtil.GetRelativePathCompat(input, file)
                            : Path.GetFileName(file);

                        byte[] sourceBytes = File.ReadAllBytes(file);
                        if (isStandaloneBin)
                        {
                            if (!StandalonePacStoredSrpBin.TryDecode(sourceBytes, out byte[] decodedSrp))
                            {
                                // 資料夾模式在掃描階段已過濾；這裡再次驗證，避免檔案在掃描後被替換。
                                throw new InvalidDataException("BIN 在匯出前未通過完整 SRP 結構驗證，已停止以免錯誤轉換：" + file);
                            }

                            sourceBytes = decodedSrp;
                            LogLine("受控 BIN SRP → SRP（已還原 PAC Data nibble）：「" + relative + "」");
                        }

                        string outputRelative = Path.ChangeExtension(relative, isSrp ? ".srp.txt" : ".var.txt");
                        string decoded = isSrp
                            ? ScriptTextCodec.DecompileSrp(sourceBytes)
                            : ScriptTextCodec.DecompileVar(sourceBytes);
                        byte[] textBytes = new UTF8Encoding(false).GetBytes(decoded);
                        stager.WriteAllBytes(outputRelative, textBytes);
                        LogLine((isStandaloneBin ? "BIN SRP" : (isSrp ? "SRP" : "VAR")) +
                                " → TXT（暫存完成）：「" + relative + "」");
                    }

                    stager.Commit();
                }

                LogLine("批次匯出完成：" + files.Count + " 個檔案。輸出既有檔案不會被覆蓋。");
            };
        }

        private static List<string> GetScriptBinaryFiles(string path, bool srpOnly, bool both)
        {
            if (File.Exists(path))
            {
                string extension = Path.GetExtension(path);
                bool isSrp = string.Equals(extension, ".srp", StringComparison.OrdinalIgnoreCase);
                bool isVar = string.Equals(extension, ".var", StringComparison.OrdinalIgnoreCase);
                bool isBin = string.Equals(extension, ".bin", StringComparison.OrdinalIgnoreCase);
                bool isStandaloneBin = false;

                if (isBin)
                {
                    if (!srpOnly && !both)
                        throw new InvalidDataException(".bin 只允許在 SRP → TXT 或 SRP + VAR → TXT 中作為受控 SRP 候選，不可當作 VAR。");
                    if (!StandalonePacStoredSrpBin.IsSupportedFile(path))
                        throw new InvalidDataException("此 .bin 未通過完整 SRP 結構驗證，不會當作 SRP 匯出：" + path);
                    isStandaloneBin = true;
                }

                bool accepted = both
                    ? (isSrp || isVar || isStandaloneBin)
                    : (srpOnly ? (isSrp || isStandaloneBin) : isVar);

                if (!accepted)
                    throw new InvalidDataException("請選擇符合目前功能的 .srp 或 .var 檔案：" + path);

                return new List<string> { path };
            }

            if (!Directory.Exists(path))
                throw new DirectoryNotFoundException("找不到 SRP／VAR 輸入檔案或資料夾：" + path);

            return Directory.EnumerateFiles(path, "*", SearchOption.AllDirectories)
                .Where(file =>
                {
                    string extension = Path.GetExtension(file);
                    bool isSrp = string.Equals(extension, ".srp", StringComparison.OrdinalIgnoreCase);
                    bool isVar = string.Equals(extension, ".var", StringComparison.OrdinalIgnoreCase);
                    bool isStandaloneBin = string.Equals(extension, ".bin", StringComparison.OrdinalIgnoreCase) &&
                                           (srpOnly || both) &&
                                           StandalonePacStoredSrpBin.IsSupportedFile(file);

                    return both
                        ? (isSrp || isVar || isStandaloneBin)
                        : (srpOnly ? (isSrp || isStandaloneBin) : isVar);
                })
                .OrderBy(file => file, StringComparer.OrdinalIgnoreCase)
                .ToList();
        }

        private static List<string> GetScriptTextFilesEnhanced(string path, bool srp)
        {
            if (File.Exists(path))
            {
                if (!string.Equals(Path.GetExtension(path), ".txt", StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("腳本來源必須是 .txt：" + path);
                return new List<string> { path };
            }

            if (!Directory.Exists(path))
                throw new DirectoryNotFoundException("找不到文字檔資料夾：" + path);

            string v1Header = srp ? "TMRHIRO-SRP-TEXT/1" : "TMRHIRO-VAR-TEXT/1";
            string v2Header = srp ? "TMRHIRO-SRP-TEXT/2" : "TMRHIRO-VAR-TEXT/2";
            string v3Header = srp ? "TMRHIRO-SRP-TEXT/3" : "TMRHIRO-VAR-TEXT/3";
            string suffix = srp ? ".srp.txt" : ".var.txt";

            List<string> results = new List<string>();
            foreach (string file in Directory.EnumerateFiles(path, "*.txt", SearchOption.AllDirectories))
            {
                string name = Path.GetFileName(file);
                if (name.EndsWith(suffix, StringComparison.OrdinalIgnoreCase) ||
                    HasTextHeaderEnhanced(file, v1Header) ||
                    HasTextHeaderEnhanced(file, v2Header) ||
                    HasTextHeaderEnhanced(file, v3Header) ||
                    (srp ? IsLegacySrpTextEnhanced(file) : IsLegacyVarTextEnhanced(file)))
                {
                    results.Add(file);
                }
            }

            return results.OrderBy(file => file, StringComparer.OrdinalIgnoreCase).ToList();
        }

        private static bool HasTextHeaderEnhanced(string path, string marker)
        {
            try
            {
                using (FileStream stream = File.OpenRead(path))
                    return ScriptTextFileCodec.HasFirstLine(stream, marker);
            }
            catch
            {
                return false;
            }
        }

        private static bool IsLegacySrpTextEnhanced(string path)
        {
            try
            {
                using (StreamReader reader = new StreamReader(path, BinaryUtil.ShiftJis, true))
                {
                    string type = reader.ReadLine() ?? string.Empty;
                    string flags = reader.ReadLine() ?? string.Empty;
                    string data = reader.ReadLine() ?? string.Empty;
                    return ScriptTextFileCodec.HasLegacySrpHeader(type, flags, data);
                }
            }
            catch
            {
                return false;
            }
        }

        private static bool IsLegacyVarTextEnhanced(string path)
        {
            try
            {
                string last = string.Empty;
                using (StreamReader reader = new StreamReader(path, BinaryUtil.ShiftJis, true))
                {
                    string? line;
                    while ((line = reader.ReadLine()) != null)
                        last = line;
                }
                return string.Equals(last, "[END]", StringComparison.Ordinal);
            }
            catch
            {
                return false;
            }
        }

    }
}
