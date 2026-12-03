using System;
using System.IO;
using System.Linq;
using TmrHiroStudio;

// .NET Framework 4.8 does not provide this attribute in its reference assemblies.
// The C# 10 compiler recognizes the well-known attribute name and emits a module initializer.
namespace System.Runtime.CompilerServices
{
    [AttributeUsage(AttributeTargets.Method, Inherited = false)]
    internal sealed class ModuleInitializerAttribute : Attribute
    {
    }
}

namespace TmrHiroStudio.Tests
{
    internal static class BatchOutputStagerTests
    {
        [System.Runtime.CompilerServices.ModuleInitializer]
        internal static void RunAll()
        {
            Run("新輸出資料夾整批提交", TestNewOutputDirectoryCommit);
            Run("既有輸出資料夾寫入成功", TestExistingOutputDirectoryCommit);
            Run("既有檔案衝突時整批不提交", TestExistingFileConflict);
            Run("拒絕重複路徑與路徑穿越", TestDuplicateAndTraversalPaths);
            Run("處理中失敗不留下半成品", TestUncommittedBatchFailure);
            Run("提交失敗可回滾且清除空目錄", TestCommitFailureRollsBack);
            Run("回滾失敗保留救援暫存", TestRollbackFailurePreservesStage);
            Console.WriteLine("[PASS] BatchOutputStager 專項測試：7 項");
        }

        private static void Run(string name, Action action)
        {
            action();
            Console.WriteLine("[PASS] BatchOutputStager：「" + name + "」");
        }

        private static void TestNewOutputDirectoryCommit()
        {
            string root = CreateTempRoot();
            try
            {
                string output = Path.Combine(root, "Output");
                using (BatchOutputStager stager = new BatchOutputStager(output))
                {
                    stager.WriteAllBytes(Path.Combine("nested", "one.bin"), new byte[] { 1, 2, 3 });
                    stager.WriteAllBytes("two.bin", new byte[] { 4, 5 });
                    Assert(stager.FileCount == 2, "暫存檔案數量不正確。");
                    Assert(FindStageDirectories(root).Length == 1, "寫入期間應只有一個 staging 目錄。");
                    stager.Commit();
                }

                Assert(File.Exists(Path.Combine(output, "nested", "one.bin")), "巢狀檔案未提交。");
                AssertBytes(new byte[] { 1, 2, 3 }, File.ReadAllBytes(Path.Combine(output, "nested", "one.bin")));
                AssertBytes(new byte[] { 4, 5 }, File.ReadAllBytes(Path.Combine(output, "two.bin")));
                Assert(FindStageDirectories(root).Length == 0, "成功提交後仍殘留 staging 目錄。");
            }
            finally
            {
                DeleteTempRoot(root);
            }
        }

        private static void TestExistingOutputDirectoryCommit()
        {
            string root = CreateTempRoot();
            try
            {
                string output = Path.Combine(root, "Output");
                Directory.CreateDirectory(output);
                File.WriteAllText(Path.Combine(output, "keep.txt"), "keep");

                using (BatchOutputStager stager = new BatchOutputStager(output))
                {
                    stager.WriteAllBytes(Path.Combine("sub", "new.bin"), new byte[] { 8, 9 });
                    stager.Commit();
                }

                Assert(File.ReadAllText(Path.Combine(output, "keep.txt")) == "keep",
                    "提交時不應更動既有的其他檔案。");
                AssertBytes(new byte[] { 8, 9 }, File.ReadAllBytes(Path.Combine(output, "sub", "new.bin")));
                Assert(FindStageDirectories(root).Length == 0, "成功提交後仍殘留 staging 目錄。");
            }
            finally
            {
                DeleteTempRoot(root);
            }
        }

        private static void TestExistingFileConflict()
        {
            string root = CreateTempRoot();
            try
            {
                string output = Path.Combine(root, "Output");
                Directory.CreateDirectory(output);
                string existing = Path.Combine(output, "two.bin");
                File.WriteAllBytes(existing, new byte[] { 0xAA, 0xBB });

                bool rejected = false;
                using (BatchOutputStager stager = new BatchOutputStager(output))
                {
                    stager.WriteAllBytes("one.bin", new byte[] { 1 });
                    stager.WriteAllBytes("two.bin", new byte[] { 2 });
                    try { stager.Commit(); }
                    catch (IOException) { rejected = true; }
                }

                Assert(rejected, "目標檔案已存在時應拒絕整批提交。");
                Assert(!File.Exists(Path.Combine(output, "one.bin")),
                    "衝突發生時，不可先提交前面的檔案。");
                AssertBytes(new byte[] { 0xAA, 0xBB }, File.ReadAllBytes(existing));
                Assert(FindStageDirectories(root).Length == 0, "拒絕提交後應清理 staging 目錄。");
            }
            finally
            {
                DeleteTempRoot(root);
            }
        }

        private static void TestDuplicateAndTraversalPaths()
        {
            string root = CreateTempRoot();
            try
            {
                string output = Path.Combine(root, "Output");
                using (BatchOutputStager stager = new BatchOutputStager(output))
                {
                    stager.WriteAllBytes(Path.Combine("folder", "file.bin"), new byte[] { 1 });
                    bool duplicateRejected = false;
                    try
                    {
                        stager.WriteAllBytes(Path.Combine("FOLDER", "FILE.BIN"), new byte[] { 2 });
                    }
                    catch (InvalidDataException) { duplicateRejected = true; }

                    bool traversalRejected = false;
                    try { stager.WriteAllBytes(Path.Combine("..", "escape.bin"), new byte[] { 3 }); }
                    catch (InvalidDataException) { traversalRejected = true; }

                    Assert(duplicateRejected, "大小寫不同但路徑相同的重複輸出應被拒絕。");
                    Assert(traversalRejected, "包含 .. 的路徑穿越應被拒絕。");
                }

                Assert(!File.Exists(Path.Combine(root, "escape.bin")), "路徑穿越測試在 staging 外建立了檔案。");
                Assert(FindStageDirectories(root).Length == 0, "無效路徑測試後應清理 staging 目錄。");
            }
            finally
            {
                DeleteTempRoot(root);
            }
        }

        private static void TestUncommittedBatchFailure()
        {
            string root = CreateTempRoot();
            try
            {
                string output = Path.Combine(root, "Output");
                Directory.CreateDirectory(output);
                bool failed = false;
                try
                {
                    using (BatchOutputStager stager = new BatchOutputStager(output))
                    {
                        stager.WriteAllBytes("first.bin", new byte[] { 1 });
                        // Simulate a later source file failing to decode or compile.
                        throw new InvalidDataException("模擬批次中途處理失敗");
                    }
                }
                catch (InvalidDataException) { failed = true; }

                Assert(failed, "測試沒有觸發預期的批次處理錯誤。");
                Assert(!File.Exists(Path.Combine(output, "first.bin")),
                    "尚未 Commit 的批次不可在輸出目錄留下半成品。");
                Assert(FindStageDirectories(root).Length == 0, "批次處理失敗後應自動清理 staging 目錄。");
            }
            finally
            {
                DeleteTempRoot(root);
            }
        }

        private static void TestCommitFailureRollsBack()
        {
            string root = CreateTempRoot();
            try
            {
                string output = Path.Combine(root, "Output");
                Directory.CreateDirectory(output);

                Action<string, string, bool> beforeMove = (source, destination, isRollback) =>
                {
                    if (!isRollback && string.Equals(Path.GetFileName(destination), "second.bin",
                        StringComparison.OrdinalIgnoreCase))
                        throw new IOException("模擬第二個檔案提交失敗");
                };

                bool failed = false;
                using (BatchOutputStager stager = new BatchOutputStager(output, beforeMove))
                {
                    stager.WriteAllBytes(Path.Combine("created", "first.bin"), new byte[] { 1, 2 });
                    stager.WriteAllBytes("second.bin", new byte[] { 3, 4 });
                    try { stager.Commit(); }
                    catch (IOException) { failed = true; }
                }

                Assert(failed, "測試沒有觸發預期的提交失敗。");
                Assert(!File.Exists(Path.Combine(output, "created", "first.bin")),
                    "提交失敗後，已移動的第一個檔案未成功回滾。");
                Assert(!Directory.Exists(Path.Combine(output, "created")),
                    "回滾成功後不應留下本次建立的空目錄。");
                Assert(FindStageDirectories(root).Length == 0, "回滾成功後 staging 目錄應清理。");
            }
            finally
            {
                DeleteTempRoot(root);
            }
        }

        private static void TestRollbackFailurePreservesStage()
        {
            string root = CreateTempRoot();
            try
            {
                string output = Path.Combine(root, "Output");
                Directory.CreateDirectory(output);

                Action<string, string, bool> beforeMove = (source, destination, isRollback) =>
                {
                    if (!isRollback && string.Equals(Path.GetFileName(destination), "second.bin",
                        StringComparison.OrdinalIgnoreCase))
                        throw new IOException("模擬第二個檔案提交失敗");
                    if (isRollback)
                        throw new IOException("模擬回滾時無法移動檔案");
                };

                IOException? failure = null;
                using (BatchOutputStager stager = new BatchOutputStager(output, beforeMove))
                {
                    stager.WriteAllBytes("first.bin", new byte[] { 0x11 });
                    stager.WriteAllBytes("second.bin", new byte[] { 0x22 });
                    try { stager.Commit(); }
                    catch (IOException ex) { failure = ex; }
                }

                Assert(failure != null, "應回報提交／回滾失敗。");
                Assert(failure!.Message.Contains("暫存資料保留於："),
                    "回滾失敗訊息必須提供救援暫存位置。");
                string[] stageDirectories = FindStageDirectories(root);
                Assert(stageDirectories.Length == 1, "回滾失敗時必須保留 staging 目錄。");
                Assert(File.Exists(Path.Combine(stageDirectories[0], "second.bin")),
                    "尚未提交的檔案應留在救援 staging 目錄。");
                Assert(File.Exists(Path.Combine(output, "first.bin")),
                    "模擬回滾失敗時，已提交但未能回復的檔案應仍在輸出目錄，不能假裝已回復。");
                Assert(!File.Exists(Path.Combine(output, "second.bin")),
                    "提交失敗的第二個檔案不應出現在輸出目錄。");
            }
            finally
            {
                DeleteTempRoot(root);
            }
        }

        private static string CreateTempRoot()
        {
            string root = Path.Combine(Path.GetTempPath(),
                "TmrHiroStudio-StagerTests-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(root);
            return root;
        }

        private static string[] FindStageDirectories(string root)
        {
            return Directory.GetDirectories(root, "Output.tmrhiro-staging-*", SearchOption.TopDirectoryOnly);
        }

        private static void DeleteTempRoot(string root)
        {
            try
            {
                if (Directory.Exists(root))
                    Directory.Delete(root, true);
            }
            catch
            {
                // A cleanup failure should be reported by the assertions, not hide the test result.
            }
        }

        private static void Assert(bool condition, string message)
        {
            if (!condition)
                throw new InvalidOperationException(message);
        }

        private static void AssertBytes(byte[] expected, byte[] actual)
        {
            if (!expected.SequenceEqual(actual))
                throw new InvalidOperationException("檔案內容與預期 bytes 不一致。");
        }
    }
}
