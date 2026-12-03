using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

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
    /// 辨識標準 SRP、Festival SRP，以及受嚴格簽章限制的 00_00 BIN 變體。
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
        /// 及經 PAC nibble swap 儲存的 FES_START 開頭；00_00 BIN 變體先檢查
        /// Type 80／Flags 0、Type 80／Flags 200 的兩筆前綴。
        /// 此方法只作快速篩選；完整記錄與變體特徵仍須由 LooksLikePacSrp 驗證。
        /// </summary>
        public static bool HasPacSrpSignature(byte[] data)
        {
            if (data == null || data.Length < 10)
                return false;

            return HasStandardPacSrpPrefix(data) ||
                   HasFestivalSrpPrefix(data) ||
                   Has00_00BinVariantPrefix(data);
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
        /// 00_00 BIN 變體必須同時符合前三筆固定結構、完整指令邊界，以及
        /// nibble swap 後可識別的 ASCII 資源標籤與 CP932／CP936 文字樣本。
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

                if (IsFestivalSrpStructure(instructions))
                    return true;

                // 目前有日文與簡體中文兩份經驗證的 00_00 樣本；此變體仍採嚴格條件，
                // HeaderCount 必須與完整解析出的筆數一致，避免把其他 count 不準的 BIN 誤收。
                if (BinaryUtil.ReadUInt32(data, 0) != (uint)instructions.Count)
                    return false;

                return Is00_00BinVariantStructure(instructions, true) ||
                       Is00_00BinVariantStructure(instructions, false);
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
        /// 快速簽章：00_00 BIN 變體前 32 bytes 必須包含兩筆完整記錄：
        /// Type 80／Flags 0／空 Data，接著 Type 80／Flags 200／16-byte Data。
        /// 僅此條件不會讓資源直接被接受；完整驗證還會檢查第三筆與全檔特徵。
        /// </summary>
        private static bool Has00_00BinVariantPrefix(byte[] data)
        {
            if (data == null || data.Length < 32)
                return false;

            uint count = BinaryUtil.ReadUInt32(data, 0);
            if (count < 1 || count > MaximumInstructionCount)
                return false;

            // 第一筆位於 offset 4，總長 6 bytes。
            if (BinaryUtil.ReadUInt16(data, 4) != 4 ||
                BinaryUtil.ReadUInt16(data, 6) != 80 ||
                BinaryUtil.ReadUInt16(data, 8) != 0)
                return false;

            // 第二筆位於 offset 10，總長 22 bytes，剛好結束於 offset 32。
            return BinaryUtil.ReadUInt16(data, 10) == 20 &&
                   BinaryUtil.ReadUInt16(data, 12) == 80 &&
                   BinaryUtil.ReadUInt16(data, 14) == 200;
        }

        /// <summary>
        /// 完整變體驗證。dataIsPacStored=true 代表每筆 Data 尚有 nibble swap；
        /// false 代表已解包的 SRP Data。檢查時只建立暫存副本，不修改輸入。
        /// </summary>
        private static bool Is00_00BinVariantStructure(
            List<SrpInstruction> instructions, bool dataIsPacStored)
        {
            if (instructions == null || instructions.Count < 12)
                return false;

            // 完整前三筆固定結構；Type／Flags／Length 都不會經過 nibble swap。
            if (instructions[0].Type != 80 || instructions[0].Flags != 0 ||
                instructions[0].Data.Length != 0 ||
                instructions[1].Type != 80 || instructions[1].Flags != 200 ||
                instructions[1].Data.Length != 16 ||
                instructions[2].Type != 80 || instructions[2].Flags != 201 ||
                instructions[2].Data.Length != 1)
                return false;

            int asciiLabels = 0;
            int assetLabels = 0;
            int cp932Messages = 0;
            int cp936Messages = 0;
            int type32Labels = 0;

            foreach (SrpInstruction instruction in instructions)
            {
                byte[] payload = NormalizeVariantDataForProbe(instruction.Data, dataIsPacStored);

                if (instruction.Type == 16 && instruction.Flags == 0 &&
                    IsAsciiIdentifier(payload, 0))
                {
                    asciiLabels++;
                }
                else if (instruction.Type == 16 && instruction.Flags == 2 &&
                         payload.Length > 2 && payload[0] == 0x01 && payload[1] == 0x02 &&
                         IsAsciiIdentifier(payload, 2))
                {
                    assetLabels++;
                }
                else if (instruction.Type == 0 && instruction.Flags == 0)
                {
                    // 兩筆訊息必須至少共同符合其中一種編碼，避免把不同編碼的零散資料混合計數。
                    if (IsEncodingRoundTrip(payload, BinaryUtil.ShiftJisStrict))
                        cp932Messages++;
                    if (IsEncodingRoundTrip(payload, BinaryUtil.GbkStrict))
                        cp936Messages++;
                }
                else if (instruction.Type == 32 && instruction.Flags == 0 &&
                         payload.Length > 2 && IsAsciiIdentifier(payload, 2))
                {
                    type32Labels++;
                }
            }

            // 至少兩筆訊息必須共同符合 CP932 或 CP936 其中一種編碼；
            // 其餘互相獨立的結構特徵維持原有門檻，避免誤收一般 BIN。
            return asciiLabels >= 3 && assetLabels >= 3 &&
                   (cp932Messages >= 2 || cp936Messages >= 2) && type32Labels >= 1;
        }

        private static byte[] NormalizeVariantDataForProbe(byte[] data, bool dataIsPacStored)
        {
            if (!dataIsPacStored || data == null || data.Length == 0)
                return data ?? Array.Empty<byte>();

            byte[] normalized = (byte[])data.Clone();
            for (int i = 0; i < normalized.Length; i++)
                normalized[i] = BinaryUtil.SwapNibbles(normalized[i]);
            return normalized;
        }

        private static bool IsAsciiIdentifier(byte[] data, int start)
        {
            if (data == null || start < 0 || start >= data.Length)
                return false;

            for (int i = start; i < data.Length; i++)
            {
                byte value = data[i];
                bool valid = (value >= (byte)'A' && value <= (byte)'Z') ||
                             (value >= (byte)'a' && value <= (byte)'z') ||
                             (value >= (byte)'0' && value <= (byte)'9') ||
                             value == (byte)'_' || value == (byte)'-';
                if (!valid)
                    return false;
            }
            return true;
        }

        /// <summary>
        /// 00_00 變體的 Type 0／Flags 0 訊息可使用 CP932（日文）或 CP936／GBK（簡中）編碼。
        /// 必須嚴格解碼，且重新編碼後逐 byte 相同，不能只以「解碼沒有丟例外」判斷。
        /// </summary>
        private static bool IsEncodingRoundTrip(byte[] data, Encoding encoding)
        {
            if (data == null || data.Length == 0)
                return false;

            try
            {
                string decoded = encoding.GetString(data);
                byte[] encoded = encoding.GetBytes(decoded);
                if (encoded.Length != data.Length)
                    return false;
                for (int i = 0; i < data.Length; i++)
                    if (encoded[i] != data[i]) return false;
                return true;
            }
            catch (DecoderFallbackException)
            {
                return false;
            }
            catch (EncoderFallbackException)
            {
                return false;
            }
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
        /// 每筆 length 的定義為 4-byte Opcode + Data，不包含前方 Length 本身。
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
