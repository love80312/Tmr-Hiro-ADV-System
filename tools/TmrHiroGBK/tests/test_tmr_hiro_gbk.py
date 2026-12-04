from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tmr_hiro_gbk_patcher as patcher
import validate_repository_samples as sample_validator


def make_dialog_template(title: str, caption: str) -> bytes:
    # Standard DLGTEMPLATE with one STATIC control.
    data = bytearray(struct.pack("<IIHhhhh", 0, 0, 1, 0, 0, 120, 60))
    data.extend(b"\0\0")  # menu
    data.extend(b"\0\0")  # window class
    data.extend(title.encode("utf-16le") + b"\0\0")
    data.extend(b"\0" * ((4 - len(data) % 4) % 4))
    data.extend(struct.pack("<IIhhhhH", 0x50020000, 0, 0, 0, 100, 14, 1001))
    data.extend(struct.pack("<HH", 0xFFFF, 0x82))  # STATIC class
    data.extend(caption.encode("utf-16le") + b"\0\0")
    data.extend(b"\0\0")  # no creation data
    return bytes(data)


def read_dialog_title_and_caption(blob: bytes) -> tuple[str, str]:
    pos = 18
    _kind, _value, pos = patcher._read_var(blob, pos, len(blob))
    _kind, _value, pos = patcher._read_var(blob, pos, len(blob))
    _kind, title, pos = patcher._read_var(blob, pos, len(blob))
    pos = (pos + 3) & ~3
    pos += 18
    _kind, _class, pos = patcher._read_var(blob, pos, len(blob))
    _kind, caption, pos = patcher._read_var(blob, pos, len(blob))
    return str(title), str(caption)


class NameMarkerTests(unittest.TestCase):
    def test_locates_five_name_markers_as_one_group(self) -> None:
        image = b"header" + patcher.NAME_TOKEN_OLD_GROUP + b"tail"
        state, offset = patcher._locate_name_token_group(image)
        self.assertEqual(state, "old")
        self.assertEqual(offset, 6)

    def test_detects_converted_name_marker_group(self) -> None:
        image = b"header" + patcher.NAME_TOKEN_NEW_GROUP + b"tail"
        state, offset = patcher._locate_name_token_group(image)
        self.assertEqual(state, "new")
        self.assertEqual(offset, 6)

    def test_rejects_partial_or_ambiguous_name_marker_group(self) -> None:
        image = b"x" + patcher.NAME_TOKEN_OLD_GROUP + b"y" + patcher.NAME_TOKEN_OLD_GROUP
        with self.assertRaises(patcher.PatcherError):
            patcher._locate_name_token_group(image)


class DynamicPromptTests(unittest.TestCase):
    def test_all_known_cp932_prompts_are_converted_without_changing_storage_size(self) -> None:
        source = b"\0".join(text.encode("cp932") for text, _ in patcher.DYNAMIC_PROMPT_TEXTS) + b"\0"
        section = patcher.Section(".data", len(source), 0x3000, len(source), 0, 0xC0000040)
        fake_pe = SimpleNamespace(data=source, sections=[section])
        plan, report = patcher._dynamic_prompt_plan(fake_pe)
        self.assertEqual(report["matched_text_kinds"], len(patcher.DYNAMIC_PROMPT_TEXTS))
        self.assertEqual(report["version_specific_missing"], [])
        self.assertEqual(len(plan), len(patcher.DYNAMIC_PROMPT_TEXTS))
        converted = patcher._apply_byte_patches(source, plan)
        self.assertEqual(len(converted), len(source))

        fake_after = SimpleNamespace(data=converted, sections=[section])
        after_plan, after_report = patcher._dynamic_prompt_plan(fake_after)
        self.assertEqual(after_report["matched_text_kinds"], len(patcher.DYNAMIC_PROMPT_TEXTS))
        self.assertEqual(after_plan, [])

    def test_prompt_replacement_fits_original_cp932_storage(self) -> None:
        for original_text, translated_text in patcher.DYNAMIC_PROMPT_TEXTS:
            original = original_text.encode("cp932", errors="strict")
            translated = translated_text.encode("gbk", errors="strict")
            self.assertLessEqual(len(translated), len(original), original_text[:30])


class DialogTranslationTests(unittest.TestCase):
    def test_custom_name_dialog_title_and_nickname_are_translated(self) -> None:
        original = make_dialog_template("名前の入力", "渾名")
        translated, count, unresolved = patcher.rewrite_dialog_template(original, 133)
        title, caption = read_dialog_title_and_caption(translated)
        self.assertEqual(title, "姓名設定")
        self.assertEqual(caption, "暱稱")
        self.assertEqual(count, 2)
        self.assertEqual(unresolved, [])

    def test_custom_name_dictionary_covers_all_five_dialogs(self) -> None:
        required = {
            "名前の入力", "決定", "デフォルト", "氏", "名",
            "朝霞からの呼び名", "月乃からの呼び名", "夕希からの呼び名",
            "渾名", "渾名１", "渾名２",
        }
        self.assertTrue(required.issubset(patcher.DIALOG_TRANSLATIONS))

    def test_untranslated_kana_in_target_dialog_is_reported(self) -> None:
        original = make_dialog_template("未登録タイトル", "未登録")
        _translated, _count, unresolved = patcher.rewrite_dialog_template(original, 133)
        self.assertTrue(unresolved)


class RealSampleRegressionTests(unittest.TestCase):
    @staticmethod
    def repository_root() -> Path | None:
        return next(
            (parent for parent in Path(__file__).resolve().parents if (parent / "test" / "JP2.exe").is_file()),
            None,
        )

    def test_repository_jp2_full_patch_and_non_target_binary_preservation(self) -> None:
        repo_root = self.repository_root()
        if repo_root is None:
            self.skipTest("Repository test/JP2.exe is not present in this local test checkout.")
        sample = repo_root / "test" / "JP2.exe"
        original = sample.read_bytes()
        analysis = patcher.analyze_bytes(original, str(sample))
        output, report = patcher.patch_bytes(original, str(sample))
        preservation = sample_validator.audit_binary_preservation(original, output, analysis)

        self.assertGreater(len(output), len(original))
        self.assertTrue(report["resolver_unchanged"])
        self.assertTrue(preservation["non_target_bytes_preserved"])
        self.assertEqual(preservation["unexpected_changed_bytes"], 0)
        self.assertEqual(report["dynamic_prompts"]["matched_text_kinds"], report["dynamic_prompts"]["total_text_kinds"])
        self.assertGreaterEqual(report["dialog_resources"]["translated_strings"], 80)
        self.assertTrue({103, 104, 132, 133, 134}.issubset(
            set(report["dialog_resources"]["found_ids"])
        ))
        self.assertEqual(patcher.analyze_bytes(output)["status"], "already_gbk")

    def test_jp_and_cn_identical_outputs_are_explained_by_normalized_source_bytes(self) -> None:
        repo_root = self.repository_root()
        if repo_root is None:
            self.skipTest("Repository test/JP2.exe is not present in this local test checkout.")
        jp_path = repo_root / "test" / "jp.exe"
        cn_path = repo_root / "test" / "CN.exe"
        if not jp_path.is_file() or not cn_path.is_file():
            self.skipTest("Repository test/jp.exe and test/CN.exe are not both present.")

        jp_source = jp_path.read_bytes()
        cn_source = cn_path.read_bytes()
        jp_analysis = patcher.analyze_bytes(jp_source, str(jp_path))
        cn_analysis = patcher.analyze_bytes(cn_source, str(cn_path))
        jp_output, _jp_report = patcher.patch_bytes(jp_source, str(jp_path))
        cn_output, _cn_report = patcher.patch_bytes(cn_source, str(cn_path))

        jp_preservation = sample_validator.audit_binary_preservation(jp_source, jp_output, jp_analysis)
        cn_preservation = sample_validator.audit_binary_preservation(cn_source, cn_output, cn_analysis)
        comparison = sample_validator.compare_normalized_outputs(
            jp_source, jp_output, cn_source, cn_output
        )

        self.assertTrue(jp_preservation["non_target_bytes_preserved"])
        self.assertTrue(cn_preservation["non_target_bytes_preserved"])
        self.assertTrue(comparison["outputs_byte_identical"])
        self.assertGreater(comparison["source_different_bytes"], 0)
        self.assertEqual(
            comparison["source_differences_normalized_by_patch"],
            comparison["source_different_bytes"],
        )
        self.assertEqual(comparison["unexplained_source_differences"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
