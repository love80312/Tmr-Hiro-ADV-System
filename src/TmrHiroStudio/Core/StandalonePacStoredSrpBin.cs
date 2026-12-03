using System;
using System.IO;

namespace TmrHiroStudio.Core
{
    /// <summary>
    /// 驗證並解碼直接取得的 PAC 儲存態 SRP .bin。
    /// 未通過 ScriptCodec 完整 SRP 辨識的 BIN 不得進入 SRP 文字匯出流程。
    /// </summary>
    internal static class StandalonePacStoredSrpBin
    {
        private const long MaximumProbeSize = 256L * 1024L * 1024L;
        private const int MinimumProbeSize = 10;

        public static bool IsSupported(byte[] data)
        {
            if (data == null || data.Length < MinimumProbeSize || data.LongLength > MaximumProbeSize)
                return false;

            return ScriptCodec.LooksLikePacSrp(data);
        }

        public static bool IsSupportedFile(string path)
        {
            if (string.IsNullOrWhiteSpace(path))
                return false;

            try
            {
                FileInfo info = new FileInfo(path);
                if (!info.Exists || info.Length < MinimumProbeSize || info.Length > MaximumProbeSize)
                    return false;

                return IsSupported(File.ReadAllBytes(path));
            }
            catch
            {
                return false;
            }
        }

        /// <summary>
        /// .bin 代表 PAC 儲存態資源；通過完整 SRP 簽章後，只還原每筆指令的 Data nibble。
        /// </summary>
        public static bool TryDecode(byte[] pacStoredData, out byte[] decodedSrp)
        {
            decodedSrp = Array.Empty<byte>();
            if (!IsSupported(pacStoredData))
                return false;

            try
            {
                decodedSrp = ScriptCodec.TransformPacScriptLayer(pacStoredData);
                return true;
            }
            catch
            {
                decodedSrp = Array.Empty<byte>();
                return false;
            }
        }
    }
}
