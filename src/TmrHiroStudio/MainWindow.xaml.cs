using Microsoft.Win32;
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using TmrHiroStudio.Core;

namespace TmrHiroStudio
{
    public partial class MainWindow : Window
    {
        private const int MaximumPendingLogLines = 5000;
        private const int MaximumDisplayedLogLines = 3000;
        private const int LogFlushBatchSize = 250;

        private readonly object _logSync = new object();
        private readonly Queue<string> _pendingLogLines = new Queue<string>();
        private bool _logFlushScheduled;
        private int _droppedPendingLogLines;
        private bool _isBusy;

        public MainWindow()
        {
            InitializeComponent();

            // 免安裝版預設將輸出放在程式目錄下的 Output；啟動時不建立資料夾。
            string outputRoot = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Output");
            PacExtractOutput.Text = Path.Combine(outputRoot, "PAC_Extracted");
            GrdExtractOutput.Text = Path.Combine(outputRoot, "GRD_PNG");
            GrdBuildOutput.Text = Path.Combine(outputRoot, "GRD_Built");
            ScriptExportOutput.Text = Path.Combine(outputRoot, "Script_Text");
            ScriptBuildOutput.Text = Path.Combine(outputRoot, "Script_Built");

            LogLine("TmrHiroStudio 已啟動。請先使用原始資源副本進行測試。");
            LogLine("檔案／資料夾選擇會優先使用目前欄位路徑，其次使用上次路徑，最後使用程式所在目錄。");
        }

        /// <summary>
        /// 背景工作只將訊息放入執行緒安全佇列；UI 執行緒每次合併最多 250 行，
        /// 避免大量資源逐筆記錄時，為每一行都建立 Dispatcher 工作。
        /// </summary>
        private void LogLine(string message)
        {
            string line = "[" + DateTime.Now.ToString("HH:mm:ss") + "] " + (message ?? string.Empty);
            bool scheduleFlush = false;

            lock (_logSync)
            {
                while (_pendingLogLines.Count >= MaximumPendingLogLines)
                {
                    _pendingLogLines.Dequeue();
                    _droppedPendingLogLines++;
                }

                _pendingLogLines.Enqueue(line);
                if (!_logFlushScheduled)
                {
                    _logFlushScheduled = true;
                    scheduleFlush = true;
                }
            }

            if (scheduleFlush && !Dispatcher.HasShutdownStarted && !Dispatcher.HasShutdownFinished)
                Dispatcher.BeginInvoke(DispatcherPriority.Background, new Action(FlushPendingLogLines));
        }

        private void FlushPendingLogLines()
        {
            if (!Dispatcher.CheckAccess())
            {
                Dispatcher.BeginInvoke(DispatcherPriority.Background, new Action(FlushPendingLogLines));
                return;
            }

            List<string> batch = new List<string>(LogFlushBatchSize + 1);
            bool scheduleNextBatch;
            lock (_logSync)
            {
                if (_droppedPendingLogLines > 0)
                {
                    batch.Add("[記錄佇列] 等候期間訊息過多，已略過較舊的 " +
                        _droppedPendingLogLines.ToString("N0") + " 行。");
                    _droppedPendingLogLines = 0;
                }

                int take = Math.Min(LogFlushBatchSize, _pendingLogLines.Count);
                for (int i = 0; i < take; i++)
                    batch.Add(_pendingLogLines.Dequeue());

                scheduleNextBatch = _pendingLogLines.Count > 0;
                if (!scheduleNextBatch)
                    _logFlushScheduled = false;
            }

            if (batch.Count > 0)
            {
                LogBox.AppendText(string.Join(Environment.NewLine, batch) + Environment.NewLine);
                TrimDisplayedLogLines();
                LogBox.CaretIndex = LogBox.Text.Length;
                LogBox.ScrollToEnd();
            }

            if (scheduleNextBatch && !Dispatcher.HasShutdownStarted && !Dispatcher.HasShutdownFinished)
                Dispatcher.BeginInvoke(DispatcherPriority.Background, new Action(FlushPendingLogLines));
        }

        private void TrimDisplayedLogLines()
        {
            int excessLines = LogBox.LineCount - MaximumDisplayedLogLines;
            if (excessLines <= 0)
                return;

            string current = LogBox.Text;
            int cutOffset = 0;
            for (int i = 0; i < excessLines; i++)
            {
                int newline = current.IndexOf('\n', cutOffset);
                if (newline < 0)
                {
                    cutOffset = current.Length;
                    break;
                }
                cutOffset = newline + 1;
            }

            if (cutOffset > 0)
            {
                LogBox.Select(0, cutOffset);
                LogBox.SelectedText = string.Empty;
            }
        }

        /// <summary>
        /// 所有 WPF 控制項都在 UI 執行緒讀取；Task.Run 只執行已擷取參數的背景工作。
        /// </summary>
        private async Task RunOperation(string title, Func<Action> prepareOperation)
        {
            if (_isBusy)
            {
                LogLine("略過：目前已有工作正在執行。");
                return;
            }

            Action operation;
            try
            {
                operation = prepareOperation();
                if (operation == null)
                    throw new InvalidOperationException("沒有建立可執行的工作。");
            }
            catch (Exception ex)
            {
                LogLine("準備失敗：" + ex.Message);
                MessageBox.Show(ex.Message, title + "失敗", MessageBoxButton.OK, MessageBoxImage.Error);
                StatusText.Text = "準備失敗";
                return;
            }

            _isBusy = true;
            MainTabs.IsEnabled = false;
            BusyProgress.Visibility = Visibility.Visible;
            StatusText.Text = "處理中：" + title;
            LogLine("開始：" + title);

            try
            {
                await Task.Run(operation);
                LogLine("完成：" + title);
                StatusText.Text = "完成：" + title;
            }
            catch (Exception ex)
            {
                // 腳本回封的包裝錯誤已含檔名與可讀診斷；其他功能保留完整堆疊供除錯。
                if (ex is InvalidDataException && ex.InnerException != null)
                    LogLine("失敗：" + ex.Message);
                else
                    LogLine("失敗：" + ex);
                StatusText.Text = "失敗：" + title;
                MessageBox.Show(ex.Message, title + "失敗", MessageBoxButton.OK, MessageBoxImage.Error);
            }
            finally
            {
                MainTabs.IsEnabled = true;
                BusyProgress.Visibility = Visibility.Collapsed;
                _isBusy = false;
            }
        }

        private void PickFolder(TextBox target, string description)
        {
            try
            {
                string initialDirectory = PathHistory.GetInitialDirectory(target.Text, true);
                string? selected = NativeFolderPicker.Show(this, description, initialDirectory);
                if (selected == null || string.IsNullOrWhiteSpace(selected))
                    return;

                target.Text = selected;
                PathHistory.RememberFolderSelection(selected);
                StatusText.Text = "已選擇資料夾";
            }
            catch (Exception ex)
            {
                LogLine("資料夾選擇失敗：" + ex);
                MessageBox.Show(ex.Message, "選擇資料夾失敗", MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }

        private void PickFile(TextBox target, string filter)
        {
            try
            {
                OpenFileDialog dialog = new OpenFileDialog
                {
                    Filter = filter,
                    CheckFileExists = true,
                    CheckPathExists = true,
                    Multiselect = false,
                    RestoreDirectory = true,
                    InitialDirectory = PathHistory.GetInitialDirectory(target.Text, false)
                };

                if (File.Exists(target.Text))
                    dialog.FileName = Path.GetFileName(target.Text);

                if (dialog.ShowDialog(this) != true)
                    return;

                target.Text = dialog.FileName;
                PathHistory.RememberFileSelection(dialog.FileName);
                StatusText.Text = "已選擇檔案";
            }
            catch (Exception ex)
            {
                LogLine("檔案選擇失敗：" + ex);
                MessageBox.Show(ex.Message, "選擇檔案失敗", MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }

        private static string RequirePath(TextBox box, string label)
        {
            string value = (box.Text ?? string.Empty).Trim().Trim('"');
            if (string.IsNullOrWhiteSpace(value))
                throw new InvalidOperationException("請先指定「" + label + "」。");
            return Path.GetFullPath(value);
        }

        private static string GetCompiledResourcePath(string relativePath, string extension)
        {
            string suffix = extension + ".txt";
            if (relativePath.EndsWith(suffix, StringComparison.OrdinalIgnoreCase))
                return relativePath.Substring(0, relativePath.Length - suffix.Length) + extension;
            return Path.ChangeExtension(relativePath, extension);
        }

        private static List<string> GetInputFiles(string path, string extension, bool recursive = true)
        {
            if (File.Exists(path))
            {
                if (!string.Equals(Path.GetExtension(path), extension, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("檔案副檔名必須是 " + extension + "：" + path);
                return new List<string> { path };
            }

            if (!Directory.Exists(path))
                throw new DirectoryNotFoundException("找不到輸入檔案或資料夾：" + path);

            SearchOption option = recursive ? SearchOption.AllDirectories : SearchOption.TopDirectoryOnly;
            return Directory.EnumerateFiles(path, "*" + extension, option)
                .OrderBy(file => file, StringComparer.OrdinalIgnoreCase)
                .ToList();
        }

        // PAC／GRD 批次提交仍使用工作目錄；這兩個路徑檢查方法供該流程共用。
        private static void ValidateRelativeOutputPath(string relativePath)
        {
            if (string.IsNullOrWhiteSpace(relativePath) || Path.IsPathRooted(relativePath))
                throw new InvalidDataException("輸出相對路徑無效：" + relativePath);

            string normalized = relativePath.Replace(Path.AltDirectorySeparatorChar, Path.DirectorySeparatorChar);
            string[] parts = normalized.Split(Path.DirectorySeparatorChar);
            if (parts.Length == 0 || parts.Any(part => part == ".." || part == "." || string.IsNullOrWhiteSpace(part)))
                throw new InvalidDataException("輸出路徑含有不安全的目錄區段：" + relativePath);
        }

        private static void EnsureInsideDirectory(string root, string path)
        {
            string fullRoot = Path.GetFullPath(root).TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + Path.DirectorySeparatorChar;
            string fullPath = Path.GetFullPath(path);
            if (!fullPath.StartsWith(fullRoot, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("輸出路徑超出指定資料夾：" + path);
        }

        private void PacExtractFile_Click(object sender, RoutedEventArgs e)
        {
            PickFile(PacExtractInput, "PAC 封包 (*.pac)|*.pac|所有檔案 (*.*)|*.*");
        }

        private void PacExtractFolder_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(PacExtractInput, "選擇 PAC 輸入資料夾");
        }

        private void PacExtractOutput_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(PacExtractOutput, "選擇 PAC 輸出資料夾");
        }

        private void PacPackInput_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(PacPackInput, "選擇 PAC 解包資料夾");
        }

        private async void PacPack_Click(object sender, RoutedEventArgs e)
        {
            try
            {
                string input = RequirePath(PacPackInput, "解包資料夾");
                PathHistory.RememberInputPath(input);

                int version = 0;
                if (PacVersion.SelectedItem is ComboBoxItem item && item.Tag != null)
                    version = Convert.ToInt32(item.Tag);

                SaveFileDialog dialog = new SaveFileDialog
                {
                    Filter = "PAC 封包 (*.pac)|*.pac|所有檔案 (*.*)|*.*",
                    DefaultExt = ".pac",
                    AddExtension = true,
                    OverwritePrompt = true,
                    RestoreDirectory = true,
                    InitialDirectory = PathHistory.GetInitialDirectory(input, true),
                    FileName = new DirectoryInfo(input).Name + ".pac"
                };

                if (dialog.ShowDialog(this) != true)
                    return;

                string output = Path.GetFullPath(dialog.FileName);
                PathHistory.RememberFileSelection(output);
                await RunOperation("PAC 回封", () => () => PacCodec.Pack(input, output, version, LogLine));
            }
            catch (Exception ex)
            {
                LogLine("PAC 回封準備失敗：" + ex);
                MessageBox.Show(ex.Message, "PAC 回封失敗", MessageBoxButton.OK, MessageBoxImage.Error);
            }
        }

        private void GrdExtractFile_Click(object sender, RoutedEventArgs e)
        {
            PickFile(GrdExtractInput, "GRD 圖像 (*.grd)|*.grd|所有檔案 (*.*)|*.*");
        }

        private void GrdExtractFolder_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(GrdExtractInput, "選擇 GRD 輸入資料夾");
        }

        private void GrdExtractOutput_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(GrdExtractOutput, "選擇 PNG 輸出資料夾");
        }

        private void GrdBuildFile_Click(object sender, RoutedEventArgs e)
        {
            PickFile(GrdBuildInput, "PNG 圖像 (*.png)|*.png|所有檔案 (*.*)|*.*");
        }

        private void GrdBuildFolder_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(GrdBuildInput, "選擇 PNG 輸入資料夾");
        }

        private void GrdBuildOutput_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(GrdBuildOutput, "選擇 GRD 輸出資料夾");
        }

        private void ScriptExportFile_Click(object sender, RoutedEventArgs e)
        {
            PickFile(ScriptExportInput, "SRP／VAR 資源 (*.srp;*.var)|*.srp;*.var|所有檔案 (*.*)|*.*");
        }

        private void ScriptExportFolder_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(ScriptExportInput, "選擇 SRP／VAR 輸入資料夾");
        }

        private void ScriptExportOutput_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(ScriptExportOutput, "選擇文字輸出資料夾");
        }

        private void ScriptBuildFile_Click(object sender, RoutedEventArgs e)
        {
            PickFile(ScriptBuildInput, "文字檔 (*.txt)|*.txt|所有檔案 (*.*)|*.*");
        }

        private void ScriptBuildFolder_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(ScriptBuildInput, "選擇 TXT 輸入資料夾");
        }

        private void ScriptBuildOutput_Click(object sender, RoutedEventArgs e)
        {
            PickFolder(ScriptBuildOutput, "選擇二進位輸出資料夾");
        }

        private void ClearLog_Click(object sender, RoutedEventArgs e)
        {
            lock (_logSync)
            {
                _pendingLogLines.Clear();
                _droppedPendingLogLines = 0;
            }

            LogBox.Clear();
        }
    }
}
