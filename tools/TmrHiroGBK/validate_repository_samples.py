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


def git_blob_sha1(data: bytes) -> str:
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def main() -> int:
    test_dir = REPO / "test"
    artifacts = REPO / "artifacts" / "TmrHiro-GBK-Patcher"
    artifacts.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "tool": "Tmr-Hiro GBK Patcher",
        "version": "0.1.0",
        "repository_samples": {},
    }
    raw: dict[str, bytes] = {}
    for name, expected_blob_sha in SAMPLES.items():
        path = test_dir / name
        if not path.is_file():
            raise RuntimeError(f"缺少 Repository 樣本：{path}")
        data = path.read_bytes()
        actual_blob_sha = git_blob_sha1(data)
        if actual_blob_sha != expected_blob_sha:
            raise RuntimeError(f"樣本 Git blob SHA 不符：{name}；{actual_blob_sha}")
        raw[name] = data

    outputs: dict[str, bytes] = {}
    for name in ("jp.exe", "JP2.exe", "JP098.exe", "JP77.exe"):
        source = test_dir / name
        analysis = analyze_file(source)
        if analysis["status"] != "needs_patch":
            raise RuntimeError(f"原版樣本狀態錯誤：{name} => {analysis['status']}")
        if analysis["patch_count"] != 6:
            raise RuntimeError(f"預期 6 個引擎修補項目：{name} => {analysis['patch_count']}")
        output = artifacts / (Path(name).stem + "_GBK.exe")
        output.unlink(missing_ok=True)
        out_path, patch_report = patch_file(source, output)
        patched = out_path.read_bytes()
        if len(patched) != len(raw[name]):
            raise RuntimeError(f"輸出大小改變：{name}")
        if patched == raw[name]:
            raise RuntimeError(f"輸出沒有任何修改：{name}")
        if not patch_report["resolver_unchanged"]:
            raise RuntimeError(f"ACP/OEMCP 解析函式遭到修改：{name}")
        if analyze_file(out_path)["status"] != "already_gbk":
            raise RuntimeError(f"修補後狀態不是 already_gbk：{name}")
        changed = sum(a != b for a, b in zip(raw[name], patched))
        if changed != 11:
            raise RuntimeError(f"實際變更 bytes 數不是 11：{name} => {changed}")
        outputs[name] = patched
        report["repository_samples"][name] = {
            "git_blob_sha1": git_blob_sha1(raw[name]),
            "status_before": analysis["status"],
            "patch_count": patch_report["patch_count"],
            "changed_bytes": changed,
            "same_file_size": len(patched) == len(raw[name]),
            "resolver_unchanged": patch_report["resolver_unchanged"],
            "post_patch_status": "already_gbk",
            "output": out_path.name,
            "output_sha256": patch_report["output_sha256"],
        }
        print(f"PASS: {name} -> {out_path.name}; patches=6; changed bytes=11")

    # The first-generation JP sample's output must reproduce the repository's existing
    # CN.exe GBK reference exactly. This is a byte-for-byte golden regression test.
    if outputs["jp.exe"] != raw["CN.exe"]:
        raise RuntimeError("jp.exe 修補結果與既有 CN.exe 參照檔不完全一致。")
    report["jp_matches_cn_reference"] = True
    print("PASS: jp.exe patched output is byte-for-byte identical to CN.exe")

    cn_report = analyze_file(test_dir / "CN.exe")
    if cn_report["status"] != "already_gbk" or cn_report["patch_count"] != 0:
        raise RuntimeError("CN.exe 未被辨識為已完成 GBK 修改的參照檔。")
    report["repository_samples"]["CN.exe"] = {
        "git_blob_sha1": SAMPLES["CN.exe"],
        "status": cn_report["status"],
        "patch_count": cn_report["patch_count"],
    }
    print("PASS: CN.exe recognized as already GBK; no duplicate patch")

    broken_path = test_dir / "gbk改壞無自訂人名.exe"
    try:
        analyze_file(broken_path)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
