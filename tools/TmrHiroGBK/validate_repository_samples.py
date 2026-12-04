from __future__ import annotations

import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from tmr_hiro_gbk_patcher import PatcherError, PEImage, analyze_bytes, analyze_file, patch_file

SAMPLES = {
    "jp.exe": "ae92b8d3ecabc03acba9c094ba94c5fc95c8a463",
    "JP2.exe": "85971f6c3ef93a86b1550830056ded02e38d3736",
    "JP098.exe": "2d06f939a4c33bbdddb62c2e594dd3cbd2de4a4c",
    "JP77.exe": "81e1fd81b5dd2d1a4e9f89b0b1b7b7abdcd928eb",
    "CN.exe": "aa0ec58f467bac7c38bbe125e840b8c0d3041f33",
    "gbk改壞無自訂人名.exe": "a3eee22f06edecb0af8d9f582df578a6553d484b",
}
PATCH_INPUTS = ("jp.exe", "JP2.exe", "JP098.exe", "JP77.exe", "CN.exe")
NAME_DIALOGS = {103, 104, 132, 133, 134}
EXPECTED_TEXT_KINDS = {
    "jp.exe": 67,
    "JP2.exe": 68,
    "JP098.exe": 62,
    "JP77.exe": 62,
    "CN.exe": 67,
}


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _align(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def _add_allowed_range(ranges: list[tuple[int, int, str]], start: int, length: int, label: str) -> None:
    if start < 0 or length <= 0:
        raise PatcherError(f"二進位稽核範圍無效：{label}")
    ranges.append((start, start + length, label))


def _assert_u32(data: bytes, offset: int, expected: int, label: str) -> None:
    if offset < 0 or offset + 4 > len(data):
        raise PatcherError(f"二進位稽核欄位超出範圍：{label}")
    actual = struct.unpack_from("<I", data, offset)[0]
    if actual != expected:
        raise PatcherError(
            f"二進位稽核欄位不符：{label}；實際 0x{actual:X}，預期 0x{expected:X}。"
        )


def audit_binary_preservation(
    source_data: bytes,
    output_data: bytes,
    analysis: dict[str, Any],
) -> dict[str, Any]:
    """Prove that only planned byte patches, resource pointers and PE size fields changed.

    The original file must be the exact prefix of the output except for explicitly
    approved patch ranges. Newly appended bytes must contain only the rewritten
    Dialog templates, their 4-byte alignment, and PE FileAlignment padding.
    """
    source_size = len(source_data)
    if len(output_data) < source_size:
        raise PatcherError("二進位保留性驗證失敗：輸出檔比來源檔短。")

    pe = PEImage.parse(source_data)
    allowed_ranges: list[tuple[int, int, str]] = []

    # Validate each fixed-length in-place patch exactly.
    byte_patches = analysis.get("_byte_patches", [])
    for patch in byte_patches:
        offset = int(patch["offset"])
        old = bytes(patch["old"])
        new = bytes(patch["new"])
        if len(old) != len(new):
            raise PatcherError(f"二進位稽核發現非等長覆寫：{patch.get('description', offset)}")
        if source_data[offset:offset + len(old)] != old:
            raise PatcherError(f"二進位稽核來源內容不符：0x{offset:X}")
        if output_data[offset:offset + len(new)] != new:
            raise PatcherError(f"二進位稽核修補結果不符：0x{offset:X}")
        _add_allowed_range(allowed_ranges, offset, len(old), "planned-byte-patch")

    dialog_patches = sorted(analysis.get("_dialog_patches", []), key=lambda x: x["resource_id"])
    expected_suffix = bytearray()
    resource_descriptor_count = 0
    metadata_field_count = 0

    if dialog_patches:
        rsrc = pe.section_by_name(".rsrc")
        raw_start = rsrc.raw_offset
        raw_size = rsrc.raw_size
        if raw_start + raw_size != source_size:
            raise PatcherError("二進位稽核拒絕：.rsrc 並非來源檔最後一個區段。")
        for section in pe.sections:
            if section.name == ".rsrc":
                continue
            if section.virtual_address >= rsrc.virtual_address + max(rsrc.virtual_size, rsrc.raw_size):
                raise PatcherError("二進位稽核拒絕：有其他 PE 區段位於 .rsrc 之後。")

        optional = pe.optional_offset
        file_alignment = struct.unpack_from("<I", source_data, optional + 36)[0]
        section_alignment = struct.unpack_from("<I", source_data, optional + 32)[0]
        if (
            not file_alignment
            or file_alignment & (file_alignment - 1)
            or not section_alignment
            or section_alignment & (section_alignment - 1)
        ):
            raise PatcherError("二進位稽核拒絕：PE Alignment 無效。")

        # Rebuild the exact expected appended payload from the analyzed Dialog plans.
        for item in dialog_patches:
            aligned_length = _align(len(expected_suffix), 4)
            expected_suffix.extend(b"\0" * (aligned_length - len(expected_suffix)))
            relative = raw_size + len(expected_suffix)
            new_rva = rsrc.virtual_address + relative
            data_entry = int(item["data_entry"])
            old_descriptor = struct.pack("<II", int(item["old_rva"]), int(item["old_size"]))
            new_descriptor = struct.pack("<II", new_rva, len(item["template"]))
            if source_data[data_entry:data_entry + 8] != old_descriptor:
                raise PatcherError(f"Dialog {item['resource_id']} 原始 Resource Data Entry 不符。")
            if output_data[data_entry:data_entry + 8] != new_descriptor:
                raise PatcherError(f"Dialog {item['resource_id']} 新 Resource Data Entry 不符。")
            _add_allowed_range(allowed_ranges, data_entry, 8, "dialog-resource-pointer")
            expected_suffix.extend(bytes(item["template"]))
            resource_descriptor_count += 1

        new_virtual_size = raw_size + len(expected_suffix)
        new_raw_size = _align(new_virtual_size, file_alignment)
        expected_suffix.extend(b"\0" * (new_raw_size - new_virtual_size))

        section_index = next(i for i, section in enumerate(pe.sections) if section.name == ".rsrc")
        section_header = pe.section_table_offset + section_index * 40
        initialized_data = struct.unpack_from("<I", source_data, optional + 8)[0]
        new_initialized_data = initialized_data + (new_raw_size - raw_size)
        resource_directory = optional + (112 if pe.is_pe32_plus else 96)
        max_end = max(
            (new_virtual_size if section.name == ".rsrc" else max(section.virtual_size, section.raw_size))
            + section.virtual_address
            for section in pe.sections
        )
        new_size_of_image = _align(max_end, section_alignment)

        metadata = (
            (section_header + 8, new_virtual_size, "SectionHeader.VirtualSize"),
            (section_header + 16, new_raw_size, "SectionHeader.SizeOfRawData"),
            (optional + 8, new_initialized_data, "OptionalHeader.SizeOfInitializedData"),
            (resource_directory + 20, new_virtual_size, "DataDirectory.Resource.Size"),
            (optional + 56, new_size_of_image, "OptionalHeader.SizeOfImage"),
        )
        for offset, expected, label in metadata:
            _assert_u32(output_data, offset, expected, label)
            _add_allowed_range(allowed_ranges, offset, 4, label)
            metadata_field_count += 1

    if output_data[source_size:] != bytes(expected_suffix):
        raise PatcherError(
            "二進位保留性驗證失敗：輸出檔尾端含有非預期資料，或 Dialog append／padding 不符。"
        )

    # Merge the small set of explicitly approved mutation ranges into a byte mask.
    allowed = bytearray(source_size)
    for start, end, label in allowed_ranges:
        if end > source_size:
            raise PatcherError(f"二進位稽核允許範圍超出原始檔：{label}")
        allowed[start:end] = b"\x01" * (end - start)

    changed_offsets = []
    unexpected_offsets = []
    for offset, (old_byte, new_byte) in enumerate(zip(source_data, output_data[:source_size])):
        if old_byte != new_byte:
            changed_offsets.append(offset)
            if not allowed[offset]:
                unexpected_offsets.append(offset)
                if len(unexpected_offsets) >= 12:
                    break
    if unexpected_offsets:
        rendered = ", ".join(f"0x{x:X}" for x in unexpected_offsets)
        raise PatcherError("發現非目標位元組被修改：" + rendered)

    return {
        "non_target_bytes_preserved": True,
        "original_prefix_size": source_size,
        "output_size": len(output_data),
        "changed_bytes_in_original_prefix": len(changed_offsets),
        "approved_in_place_patch_ranges": len(byte_patches),
        "rewritten_resource_data_entries": resource_descriptor_count,
        "updated_pe_metadata_fields": metadata_field_count,
        "appended_resource_bytes_including_padding": len(expected_suffix),
        "unexpected_changed_bytes": 0,
    }


def compare_normalized_outputs(
    source_a: bytes,
    output_a: bytes,
    source_b: bytes,
    output_b: bytes,
) -> dict[str, Any]:
    """Explain identical outputs by proving every differing input byte was normalized."""
    same_output = output_a == output_b
    comparable_size = min(len(source_a), len(source_b))
    input_differences = [
        offset for offset in range(comparable_size) if source_a[offset] != source_b[offset]
    ]
    length_difference = abs(len(source_a) - len(source_b))
    normalized = 0
    unexplained = 0

    if same_output:
        for offset in input_differences:
            changed_a = source_a[offset] != output_a[offset]
            changed_b = source_b[offset] != output_b[offset]
            if changed_a or changed_b:
                normalized += 1
            else:
                unexplained += 1
        if length_difference:
            unexplained += length_difference
        if unexplained:
            raise PatcherError(
                "兩份輸出雖然相同，但來源差異沒有被修補範圍完整解釋；拒絕將其視為正常化結果。"
            )

    output_differences = None
    if not same_output:
        output_differences = sum(a != b for a, b in zip(output_a, output_b)) + abs(len(output_a) - len(output_b))

    return {
        "sources": ["jp.exe", "CN.exe"],
        "source_sizes": [len(source_a), len(source_b)],
        "source_different_bytes": len(input_differences) + length_difference,
        "outputs_byte_identical": same_output,
        "output_sha256": sha256_bytes(output_a) if same_output else None,
        "output_different_bytes": output_differences,
        "source_differences_normalized_by_patch": normalized if same_output else None,
        "unexplained_source_differences": unexplained if same_output else None,
        "interpretation": (
            "兩份來源只有被本工具明確改寫的位元組不同；修補後逐 byte 完全一致。"
            if same_output
            else "兩份來源修補後仍保留不同內容；輸出未被錯誤合併。"
        ),
    }


def main() -> int:
    test_dir = REPO / "test"
    artifacts = REPO / "artifacts" / "TmrHiro-GBK-Patcher"
    artifacts.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "tool": "Tmr-Hiro GBK Patcher",
        "version": "0.2.0",
        "repository_samples": {},
        "binary_preservation": {},
    }

    raw: dict[str, bytes] = {}
    for name, expected in SAMPLES.items():
        path = test_dir / name
        if not path.is_file():
            raise RuntimeError(f"缺少 Repository 樣本：{path}")
        data = path.read_bytes()
        actual = git_blob_sha1(data)
        if actual != expected:
            raise RuntimeError(f"樣本 Git blob SHA 不符：{name}；{actual}")
        raw[name] = data

    outputs: dict[str, bytes] = {}
    for name in PATCH_INPUTS:
        source = test_dir / name
        before = analyze_bytes(raw[name], str(source))
        if before["status"] != "needs_patch":
            raise RuntimeError(f"樣本修補狀態不正確：{name} => {before['status']}")
        if before["dynamic_name_tokens"]["state"] != "old":
            raise RuntimeError(f"動態人名標記狀態不正確：{name}")
        expected_kinds = EXPECTED_TEXT_KINDS[name]
        if before["dynamic_prompts"]["matched_text_kinds"] != expected_kinds:
            raise RuntimeError(
                f"設定流程字串版本指紋不符：{name} => "
                f"{before['dynamic_prompts']['matched_text_kinds']}/"
                f"{before['dynamic_prompts']['total_text_kinds']}；預期 {expected_kinds}"
            )
        found_dialogs = set(before["dialog_resources"]["found_ids"])
        missing_name_dialogs = sorted(NAME_DIALOGS - found_dialogs)
        if missing_name_dialogs:
            raise RuntimeError(f"{name} 缺少自訂姓名 Dialog：{missing_name_dialogs}")
        if before["dialog_resources"]["rewritten_dialogs"] < 6:
            raise RuntimeError(f"{name} 沒有辨識到足夠的待翻譯 Dialog。")

        output = artifacts / (Path(name).stem + "_GBK.exe")
        output.unlink(missing_ok=True)
        out_path, patch_report = patch_file(source, output)
        patched = out_path.read_bytes()

        preservation = audit_binary_preservation(raw[name], patched, before)
        after = analyze_file(out_path)
        if after["status"] != "already_gbk":
            raise RuntimeError(f"修補後仍有待處理項目：{name} => {after['status']}")
        if after["dynamic_name_tokens"]["state"] != "new":
            raise RuntimeError(f"修補後動態人名標記不是 GBK：{name}")
        if after["dialog_resources"]["rewritten_dialogs"] != 0:
            raise RuntimeError(f"修補後仍有 Dialog 未翻譯：{name}")

        outputs[name] = patched
        report["repository_samples"][name] = {
            "git_blob_sha1": git_blob_sha1(raw[name]),
            "output": out_path.name,
            "output_sha256": patch_report["output_sha256"],
            "input_size": len(raw[name]),
            "output_size": len(patched),
            "resource_growth": patch_report["dialog_resource_growth"],
            "dynamic_prompt_kinds": before["dynamic_prompts"]["matched_text_kinds"],
            "dynamic_prompt_occurrences": before["dynamic_prompts"]["matched_occurrences"],
            "version_specific_prompt_gaps": before["dynamic_prompts"]["version_specific_missing"],
            "name_token_count": 5,
            "name_dialog_ids": sorted(NAME_DIALOGS),
            "dialog_ids_rewritten": before["dialog_resources"]["rewritten_dialogs"],
            "translated_dialog_strings": before["dialog_resources"]["translated_strings"],
            "resolver_unchanged": patch_report["resolver_unchanged"],
            "post_patch_status": after["status"],
            "binary_preservation_passed": preservation["non_target_bytes_preserved"],
        }
        report["binary_preservation"][name] = preservation
        print(
            f"PASS: {name} -> {out_path.name}; "
            f"name tokens=5; prompts={before['dynamic_prompts']['matched_text_kinds']}/"
            f"{before['dynamic_prompts']['total_text_kinds']}; "
            f"dialogs={before['dialog_resources']['rewritten_dialogs']}; "
            f"non-target bytes preserved; changed-prefix-bytes="
            f"{preservation['changed_bytes_in_original_prefix']}"
        )

    pair_comparison = compare_normalized_outputs(
        raw["jp.exe"], outputs["jp.exe"], raw["CN.exe"], outputs["CN.exe"]
    )
    report["output_comparison"] = {"jp.exe_vs_CN.exe": pair_comparison}
    if pair_comparison["outputs_byte_identical"]:
        print(
            "PASS: jp.exe and CN.exe outputs are byte-identical; "
            f"{pair_comparison['source_different_bytes']} source-byte differences were normalized."
        )
    else:
        print(
            "INFO: jp.exe and CN.exe outputs remain distinct; "
            f"output differing bytes={pair_comparison['output_different_bytes']}"
        )

    broken = test_dir / "gbk改壞無自訂人名.exe"
    try:
        analyze_file(broken)
    except PatcherError as exc:
        report["repository_samples"]["gbk改壞無自訂人名.exe"] = {
            "git_blob_sha1": SAMPLES["gbk改壞無自訂人名.exe"],
            "rejected": True,
            "reason": str(exc),
        }
        print("PASS: broken forced-936 sample safely rejected")
    else:
        raise RuntimeError("錯誤固定 936 的 EXE 未被拒絕。")

    report_path = artifacts / "TmrHiro_GBK_Compatibility_Report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: report created: {report_path}")
    print(f"PASS: {len(outputs)} full GBK EXE outputs created.")
    print("PASS: all original-file bytes outside explicitly approved mutation ranges are unchanged.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (PatcherError, OSError, ValueError, struct.error, RuntimeError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(1)
