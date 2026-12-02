using System;
using System.Collections.Generic;
using System.IO;

namespace TmrHiroStudio.Core
{
    /// <summary>SRP 單筆指令；Opcode = Flags:Type（little-endian UInt32）。</summary>
    internal sealed class SrpInstruction
    {
        public short Type { get; set; }
        public short Flags { get; set; }
        public byte[] Data { get; set; } = Array.Empty<byte>();
        public int RecordOffset { get; set; }
        public int DataOffset { get; set; }
        public uint Opcode { get { return ((uint)(ushort)Flags << 16) | (ushort)Type; } }
    }

    /// <summary>
    /// Tmr-Hiro SRP 結構與 PAC 儲存層轉換。
    /// 每筆指令依 UInt16 length 解析至 EOF；一般 SRP 不強制要求特定 footer。
    /// PAC 層 nibble swap 只作用在各筆 Data，且與文字編碼完全分離。
    /// 同時辨識標準 SRP 起始指令，以及 Festival 類型以 FES_START 開頭的變體。
    /// </summary>
    internal static class ScriptCodec
    {
        private const int HeaderSize = 4;
        private const int RecordHeaderSize = 6;
        private const int MaximumInstructionCount = 1000000;

        private static readonly byte[] FestivalStartMarker =
        {
            0x46, 0x45, 0x53, 0x5f, 0x53, 0x54, 0x41, 0x52, 0x54 // FES_START
        };

        /// <summary>
        /// 快速辨識 PAC 內的 SRP 起始標記。
        /// 標準變體以 Type 80／Flags 20 開頭；Festival 變體以 Type 16／Flags 0
        /// 及經 PAC nibble swap 儲存的 FES_START 開頭。
        /// 此方法只檢查前綴；完整記錄結構仍須由 LooksLikePacSrp 驗證。
        /// </summary>
        public static bool HasPacSrpSignature(byte[] data)
        {
            if (data == null || data.Length < 10)
                return false;

            return HasStandardPacSrpPrefix(data) || HasFestivalSrpPrefix(data);
        }

        /// <summary>完整驗證 Festival SRP 變體；同時接受 PAC 儲存態及已還原態。</summary>
        public static bool HasFestivalSrpSignature(byte[] data)
        {
            if (!HasFestivalSrpPrefix(data))
                return false;

            try
            {
                List<SrpInstruction> instructions = ReadSrpInstructions(data);
                return IsFestivalSrpStructure(instructions);
            }
            catch
            {
                return false;
            }
        }

        /// <summary>
        /// 完整驗證 PAC 中的 SRP。一般格式沿用原本標記；Festival 格式要求
        /// FES_START 起始標記、有效記錄結構、訊息／Festival 控制指令及空白結尾指令。
        /// </summary>
        public static bool LooksLikePacSrp(byte[] data)
        {
            if (!HasPacSrpSignature(data))
                return false;

            try
            {
                List<SrpInstruction> instructions = ReadSrpInstructions(data);
                if (HasStandardPacSrpPrefix(data))
                    return true;

                return IsFestivalSrpStructure(instructions);
            }
            catch
            {
                return false;
            }
        }

        private static bool HasStandardPacSrpPrefix(byte[] data)
        {
            return data != null && data.Length >= 10 &&
                   BinaryUtil.ReadUInt16(data, 4) == 6 &&
                   BinaryUtil.ReadUInt32(data, 6) == 0x00140050;
        }

        /// <summary>
        /// Festival 原始 PAC 資料的第一筆記錄為 Length=13、Type=16、Flags=0，
        /// Data 經 nibble swap 後為 ASCII FES_START。已解包的 SRP 則直接保存該字串。
        /// </summary>
        private static bool HasFestivalSrpPrefix(byte[] data)
        {
            if (data == null || data.Length < HeaderSize + RecordHeaderSize + FestivalStartMarker.Length)
                return false;

            if (BinaryUtil.ReadUInt16(data, 4) != 4 + FestivalStartMarker.Length ||
                BinaryUtil.ReadUInt16(data, 6) != 16 ||
                BinaryUtil.ReadUInt16(data, 8) != 0)
                return false;

            bool plainMatch = true;
            bool swappedMatch = true;
            int markerOffset = HeaderSize + RecordHeaderSize;
            for (int i = 0; i < FestivalStartMarker.Length; i++)
            {
                byte value = data[markerOffset + i];
                if (value != FestivalStartMarker[i])
                    plainMatch = false;
                if (BinaryUtil.SwapNibbles(value) != FestivalStartMarker[i])
                    swappedMatch = false;
                if (!plainMatch && !swappedMatch)
                    return false;
            }

            return plainMatch || swappedMatch;
        }

        private static bool IsFestivalSrpStructure(List<SrpInstruction> instructions)
        {
            if (instructions == null || instructions.Count < 4)
                return false;

            SrpInstruction first = instructions[0];
            if (first.Type != 16 || first.Flags != 0 || first.Data.Length != FestivalStartMarker.Length)
                return false;

            bool hasMessage = false;
            bool hasFestivalControl = false;
            foreach (SrpInstruction instruction in instructions)
            {
                if (instruction.Opcode == 0x00150050u)
                    hasMessage = true;
                if (instruction.Opcode == 0x00140050u)
                    hasFestivalControl = true;
            }

            SrpInstruction last = instructions[instructions.Count - 1];
            bool hasExpectedFooter = last.Type == 16 && last.Flags == 3 && last.Data.Length == 0;
            return hasMessage && hasFestivalControl && hasExpectedFooter;
        }

        /// <summary>只轉換每筆 Data；count、length、Type、Flags 均保持不變。</summary>
        public static byte[] TransformPacScriptLayer(byte[] input)
        {
            if (!LooksLikePacSrp(input))
                throw new InvalidDataException("SRP 資源不符合 Tmr-Hiro PAC script 標記或指令結構。");

            List<SrpInstruction> instructions = ReadSrpInstructions(input);
            byte[] result = (byte[])input.Clone();
            foreach (SrpInstruction instruction in instructions)
            {
                for (int i = 0; i < instruction.Data.Length; i++)
                {
                    int offset = instruction.DataOffset + i;
                    result[offset] = BinaryUtil.SwapNibbles(result[offset]);
                }
            }
            return result;
        }

        /// <summary>
        /// 讀取 UInt32 count 欄位後依 length 解析至 EOF。
        /// count 保留作為 metadata，不作截斷條件：已知舊遊戲樣本存在 count 不準確的情況。
        /// 每筆 length 的定義為 4-byte Opcode + Data，不包含前方 2-byte length。
        /// </summary>
        public static List<SrpInstruction> ReadSrpInstructions(byte[] data)
        {
            if (data == null || data.Length < HeaderSize + RecordHeaderSize)
                throw new InvalidDataException("SRP 檔案太短，沒有完整指令。");
            _ = BinaryUtil.ReadUInt32(data, 0);

            List<SrpInstruction> instructions = new List<SrpInstruction>();
            int position = HeaderSize;
            while (position < data.Length)
            {
                if (instructions.Count >= MaximumInstructionCount)
                    throw new InvalidDataException("SRP 指令數量超出安全上限。");
                if (position > data.Length - RecordHeaderSize)
                    throw new InvalidDataException("SRP 最後一筆指令標頭遭截斷。");

                ushort length = BinaryUtil.ReadUInt16(data, position);
                if (length < 4)
                    throw new InvalidDataException("SRP 指令 length 小於 4。");
                int recordSize = checked(2 + (int)length);
                BinaryUtil.EnsureRange(data.Length, position, recordSize, "SRP record");

                short type = unchecked((short)BinaryUtil.ReadUInt16(data, position + 2));
                short flags = unchecked((short)BinaryUtil.ReadUInt16(data, position + 4));
                int dataLength = length - 4;
                int dataOffset = position + RecordHeaderSize;
                byte[] payload = new byte[dataLength];
                if (dataLength > 0) Buffer.BlockCopy(data, dataOffset, payload, 0, dataLength);

                instructions.Add(new SrpInstruction
                {
                    Type = type,
                    Flags = flags,
                    Data = payload,
                    RecordOffset = position,
                    DataOffset = dataOffset
                });
                position += recordSize;
            }

            if (position != data.Length || instructions.Count == 0)
                throw new InvalidDataException("SRP 指令結構未完整覆蓋檔案。");
            return instructions;
        }

        public static string DecompileSrp(byte[] srpBytes) { return ScriptTextCodec.DecompileSrp(srpBytes); }
        public static byte[] CompileSrp(string text) { return ScriptTextCodec.CompileSrp(text); }
        public static string DecompileVar(byte[] data) { return ScriptTextCodec.DecompileVar(data); }
        public static byte[] CompileVar(string text) { return ScriptTextCodec.CompileVar(text); }
    }
}
