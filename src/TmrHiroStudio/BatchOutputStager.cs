using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace TmrHiroStudio
{
    /// <summary>
    /// 批次檔案輸出暫存器。每次只需在記憶體保留目前處理中的單一檔案；
    /// 全部寫入成功後才提交，遇到目的檔衝突時不覆蓋既有內容。
    /// </summary>
    internal sealed class BatchOutputStager : IDisposable
    {
        private sealed class StagedFile
        {
            public string RelativePath { get; set; } = string.Empty;
            public string StagedPath { get; set; } = string.Empty;
        }

        private readonly string _outputRoot;
        private readonly string _stageRoot;
        private readonly Action<string, string, bool>? _beforeFileMove;
        private readonly List<StagedFile> _files = new List<StagedFile>();
        private readonly HashSet<string> _relativePaths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        private bool _committed;
        private bool _preserveStageForRecovery;

        public BatchOutputStager(string outputRoot)
            : this(outputRoot, null)
        {
        }

        // Internal seam for deterministic filesystem-failure regression tests.
        // Production callers use the public one-argument constructor.
        internal BatchOutputStager(string outputRoot, Action<string, string, bool>? beforeFileMove)
        {
            _beforeFileMove = beforeFileMove;
            if (string.IsNullOrWhiteSpace(outputRoot))
                throw new ArgumentException("輸出資料夾不可為空白。", nameof(outputRoot));

            _outputRoot = Path.GetFullPath(outputRoot);
            if (File.Exists(_outputRoot))
                throw new IOException("輸出路徑目前是檔案，不是資料夾：" + _outputRoot);

            string trimmedOutput = _outputRoot.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            string? parent = Path.GetDirectoryName(trimmedOutput);
            if (string.IsNullOrWhiteSpace(parent))
                throw new InvalidOperationException("無法在輸出資料夾旁建立安全的暫存目錄。");

            Directory.CreateDirectory(parent);
            string leafName = Path.GetFileName(trimmedOutput);
            _stageRoot = Path.Combine(parent, leafName + ".tmrhiro-staging-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(_stageRoot);
        }

        public int FileCount { get { return _files.Count; } }

        public void WriteAllBytes(string relativePath, byte[] content)
        {
            if (content == null)
                throw new ArgumentNullException(nameof(content));

            string normalized = NormalizeRelativePath(relativePath);
            if (!_relativePaths.Add(normalized))
                throw new InvalidDataException("不同來源會產生相同輸出路徑：" + normalized);

            string stagedPath = Path.GetFullPath(Path.Combine(_stageRoot, normalized));
            EnsureInsideDirectory(_stageRoot, stagedPath);
            string? directory = Path.GetDirectoryName(stagedPath);
            if (!string.IsNullOrEmpty(directory))
                Directory.CreateDirectory(directory);

            using (FileStream output = new FileStream(stagedPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                output.Write(content, 0, content.Length);

            _files.Add(new StagedFile { RelativePath = normalized, StagedPath = stagedPath });
        }

        public void Commit()
        {
            if (_committed)
                throw new InvalidOperationException("這批輸出已經提交，不能重複提交。");
            if (_files.Count == 0)
                throw new InvalidDataException("批次處理沒有產生任何輸出檔案。");

            if (File.Exists(_outputRoot))
                throw new IOException("輸出路徑已變成檔案，無法提交：" + _outputRoot);

            // 新輸出資料夾可直接以同磁碟 rename 一次提交。
            if (!Directory.Exists(_outputRoot))
            {
                Directory.Move(_stageRoot, _outputRoot);
                _committed = true;
                return;
            }

            // 先檢查整批衝突，避免移動到一半才發現既有翻譯或資源檔。
            foreach (StagedFile file in _files)
            {
                string destination = Path.GetFullPath(Path.Combine(_outputRoot, file.RelativePath));
                EnsureInsideDirectory(_outputRoot, destination);
                if (File.Exists(destination) || Directory.Exists(destination))
                    throw new IOException("輸出檔案或資料夾已存在，為保護既有資料而停止：" + destination);

                string? parent = Path.GetDirectoryName(destination);
                while (!string.IsNullOrEmpty(parent) &&
                       parent.StartsWith(_outputRoot, StringComparison.OrdinalIgnoreCase))
                {
                    if (File.Exists(parent))
                        throw new IOException("輸出路徑的父層目前是檔案：" + parent);
                    if (string.Equals(parent, _outputRoot, StringComparison.OrdinalIgnoreCase))
                        break;
                    parent = Path.GetDirectoryName(parent);
                }
            }

            List<Tuple<string, string>> moved = new List<Tuple<string, string>>();
            List<string> createdDirectories = new List<string>();
            try
            {
                foreach (StagedFile file in _files)
                {
                    string destination = Path.GetFullPath(Path.Combine(_outputRoot, file.RelativePath));
                    string? destinationDirectory = Path.GetDirectoryName(destination);
                    if (!string.IsNullOrEmpty(destinationDirectory))
                        EnsureDestinationDirectory(destinationDirectory, createdDirectories);

                    MoveFile(file.StagedPath, destination, false);
                    moved.Add(Tuple.Create(destination, file.StagedPath));
                }
            }
            catch (Exception commitException)
            {
                bool rollbackSucceeded = true;
                for (int i = moved.Count - 1; i >= 0; i--)
                {
                    try
                    {
                        string destination = moved[i].Item1;
                        string stagedPath = moved[i].Item2;
                        string? stagedDirectory = Path.GetDirectoryName(stagedPath);
                        if (!string.IsNullOrEmpty(stagedDirectory))
                            Directory.CreateDirectory(stagedDirectory);
                        if (File.Exists(destination) && !File.Exists(stagedPath))
                            MoveFile(destination, stagedPath, true);
                    }
                    catch
                    {
                        rollbackSucceeded = false;
                    }
                }

                // Do not leave empty output subdirectories behind after an aborted batch.
                RemoveCreatedDirectories(createdDirectories);

                if (!rollbackSucceeded)
                {
                    _preserveStageForRecovery = true;
                    throw new IOException(
                        "批次提交失敗，且自動回復未能全部完成。暫存資料保留於：" + _stageRoot +
                        "。請勿刪除該資料夾，先檢查其中可救回的檔案。原始錯誤：" + commitException.Message,
                        commitException);
                }

                throw;
            }

            _committed = true;
            TryDeleteStageDirectory();
        }

        public void Dispose()
        {
            if (!_committed && !_preserveStageForRecovery)
                TryDeleteStageDirectory();
        }

        private void MoveFile(string source, string destination, bool isRollback)
        {
            _beforeFileMove?.Invoke(source, destination, isRollback);
            File.Move(source, destination);
        }

        private void EnsureDestinationDirectory(string directory, List<string> createdDirectories)
        {
            string root = _outputRoot.TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            string current = Path.GetFullPath(directory);
            List<string> missing = new List<string>();

            while (!string.Equals(current, root, StringComparison.OrdinalIgnoreCase))
            {
                if (Directory.Exists(current))
                    break;

                missing.Add(current);
                string? parent = Path.GetDirectoryName(current);
                if (string.IsNullOrEmpty(parent) ||
                    !parent.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                    break;

                current = parent;
            }

            Directory.CreateDirectory(directory);
            for (int i = missing.Count - 1; i >= 0; i--)
                createdDirectories.Add(missing[i]);
        }

        private static void RemoveCreatedDirectories(List<string> createdDirectories)
        {
            for (int i = createdDirectories.Count - 1; i >= 0; i--)
            {
                try
                {
                    if (Directory.Exists(createdDirectories[i]))
                        Directory.Delete(createdDirectories[i], false);
                }
                catch
                {
                    // Keep non-empty or externally modified directories intact.
                }
            }
        }

        private string NormalizeRelativePath(string relativePath)
        {
            if (string.IsNullOrWhiteSpace(relativePath) || Path.IsPathRooted(relativePath))
                throw new InvalidDataException("輸出相對路徑無效：" + relativePath);

            string normalized = relativePath.Replace(Path.AltDirectorySeparatorChar, Path.DirectorySeparatorChar);
            string[] parts = normalized.Split(Path.DirectorySeparatorChar);
            char[] invalidFileNameChars = Path.GetInvalidFileNameChars();
            if (parts.Any(part => part == ".." || part == "." || string.IsNullOrWhiteSpace(part) ||
                                  part.IndexOfAny(invalidFileNameChars) >= 0))
                throw new InvalidDataException("輸出路徑含有不安全或無效的目錄區段：" + relativePath);

            return normalized;
        }

        private static void EnsureInsideDirectory(string root, string path)
        {
            string fullRoot = Path.GetFullPath(root).TrimEnd(
                Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar) + Path.DirectorySeparatorChar;
            string fullPath = Path.GetFullPath(path);
            if (!fullPath.StartsWith(fullRoot, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("輸出路徑超出指定資料夾：" + path);
        }

        private void TryDeleteStageDirectory()
        {
            try
            {
                if (Directory.Exists(_stageRoot))
                    Directory.Delete(_stageRoot, true);
            }
            catch
            {
                // 暫存清理失敗不應覆蓋主要轉換或提交錯誤。
            }
        }
    }
}
