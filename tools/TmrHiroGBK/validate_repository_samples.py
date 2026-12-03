from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from tmr_hiro_gbk_patcher import PatcherError, analyze_file, patch_file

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


def main() -> int:
    test_dir = REPO / "test"
    artifacts = REPO / "artifacts" / "TmrHiro-GBK-Patcher"
    artifacts.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "tool": "Tmr-Hiro GBK Patcher",
        "version": "0.2.0",
        "repository_samples": {},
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
        before = analyze_file(source)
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
        if len(patched) <= len(raw[name]):
            raise RuntimeError(f"Dialog 資源沒有正確擴充：{name}")
        if not patch_report["resolver_unchanged"]:
            raise RuntimeError(f"ACP/OEMCP 解析函式遭到修改：{name}")
        if patch_report["dynamic_name_tokens"]["token_count"] != 5:
            raise RuntimeError(f"動態人名標記未完整處理：{name}")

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
        }
        print(
            f"PASS: {name} -> {out_path.name}; "
            f"name tokens=5; prompts={before['dynamic_prompts']['matched_text_kinds']}/{before['dynamic_prompts']['total_text_kinds']}; "
            f"dialogs={before['dialog_resources']['rewritten_dialogs']}"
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
