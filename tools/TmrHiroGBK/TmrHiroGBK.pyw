"""Double-click GUI for Tmr-Hiro GBK Patcher 0.2.0."""
from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from tmr_hiro_gbk_patcher import PatcherError, analyze_file, patch_file


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Tmr-Hiro GBK Patcher 0.2.0")
        self.geometry("820x570")
        self.minsize(720, 500)
        self.source = tk.StringVar()
        self.output = tk.StringVar()
        self.status = tk.StringVar(value="選擇 Tmr-Hiro ADV System 的原版 EXE。")
        self._build()

    def _build(self) -> None:
        root = ttk.Frame(self, padding=14)
        root.pack(fill="both", expand=True)
        ttk.Label(
            root, text="Tmr-Hiro ADV System 專用 GBK 修補器",
            font=("Microsoft JhengHei UI", 15, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            root,
            text="修正引擎字型、TWB 標點、動態姓名標記、設定流程與錯誤提示及指定 Dialog；保留 ACP／OEMCP 解析函式。",
            wraplength=770,
        ).pack(anchor="w", pady=(5, 14))

        ttk.Label(root, text="原版 EXE").pack(anchor="w")
        line = ttk.Frame(root)
        line.pack(fill="x", pady=(3, 10))
        ttk.Entry(line, textvariable=self.source).pack(side="left", fill="x", expand=True)
        ttk.Button(line, text="瀏覽…", command=self._choose_source).pack(side="left", padx=(8, 0))

        ttk.Label(root, text="輸出 EXE（留空則自動命名為 *_GBK.exe）").pack(anchor="w")
        out_line = ttk.Frame(root)
        out_line.pack(fill="x", pady=(3, 10))
        ttk.Entry(out_line, textvariable=self.output).pack(side="left", fill="x", expand=True)
        ttk.Button(out_line, text="另存為…", command=self._choose_output).pack(side="left", padx=(8, 0))

        actions = ttk.Frame(root)
        actions.pack(fill="x", pady=(4, 10))
        ttk.Button(actions, text="分析 EXE", command=self._inspect).pack(side="left")
        ttk.Button(actions, text="製作 GBK 版 EXE", command=self._patch).pack(side="left", padx=(8, 0))

        ttk.Label(root, text="分析與執行記錄").pack(anchor="w")
        self.log = tk.Text(root, height=17, wrap="word", state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, pady=(4, 8))
        ttk.Label(root, textvariable=self.status).pack(anchor="w")

    def _append(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text.rstrip() + "\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _choose_source(self) -> None:
        path = filedialog.askopenfilename(
            title="選擇原版 EXE",
            filetypes=[("Windows EXE", "*.exe"), ("所有檔案", "*.*")],
        )
        if path:
            self.source.set(path)
            if not self.output.get().strip():
                p = Path(path)
                self.output.set(str(p.with_name(p.stem + "_GBK.exe")))

    def _choose_output(self) -> None:
        source = Path(self.source.get()) if self.source.get().strip() else None
        default = (source.stem + "_GBK.exe") if source else "game_GBK.exe"
        path = filedialog.asksaveasfilename(
            title="輸出 GBK 版 EXE", defaultextension=".exe", initialfile=default,
            filetypes=[("Windows EXE", "*.exe")],
        )
        if path:
            self.output.set(path)

    def _inspect(self) -> None:
        source = self.source.get().strip()
        if not source:
            messagebox.showwarning("尚未選擇檔案", "請先選擇原版 EXE。")
            return
        try:
            report = analyze_file(source)
            self._append(
                f"檔案：{report['source']}\n"
                f"引擎辨識：PASS（{report['engine']['architecture']}）\n"
                f"狀態：{report['status']}\n"
                f"字型字元集：{report['font_charset']['current']} → {report['font_charset']['target']}\n"
                f"TWB 標點表：已辨識 {report['twb_punctuation_table']['mapped_entries']} 組\n"
                f"動態姓名標記：{report['dynamic_name_tokens']['state']}，共 5 個（含 $β 自訂姓名）\n"
                f"引擎 UI 字串：{report['dynamic_prompts']['matched_text_kinds']}/{report['dynamic_prompts']['total_text_kinds']} 種，"
                f"{report['dynamic_prompts']['matched_occurrences']} 個位置\n"
                f"Dialog：{report['dialog_resources']['rewritten_dialogs']} 個待翻譯，"
                f"已辨識 ID：{report['dialog_resources']['found_ids']}\n"
                f"預計位元組修補範圍：{report['planned_byte_ranges']}\n"
                f"代碼頁解析函式：{report['codepage_resolver']['function_rva']}（不修改）\n"
                f"SHA-256：{report['sha256']}"
            )
            self.status.set("分析完成；原始 EXE 未修改。")
            if report["status"] == "already_gbk":
                messagebox.showinfo("已是完整 GBK 版", "此 EXE 已包含本工具支援的完整修改。")
        except (PatcherError, OSError) as exc:
            self.status.set("分析失敗；沒有修改任何檔案。")
            self._append(f"[ERROR] {exc}")
            messagebox.showerror("無法辨識或分析", str(exc))

    def _patch(self) -> None:
        source = self.source.get().strip()
        if not source:
            messagebox.showwarning("尚未選擇檔案", "請先選擇原版 EXE。")
            return
        output = self.output.get().strip() or None
        if not messagebox.askyesno(
            "確認製作 GBK 版",
            "將另存一份 GBK 版 EXE，並擴充指定 Dialog 資源；不會覆蓋原始檔。\n\n是否繼續？",
        ):
            return
        try:
            path, report = patch_file(source, output)
            self._append(
                f"[PASS] 已輸出：{path}\n"
                f"動態姓名標記：{report['dynamic_name_tokens']['token_count']} 個\n"
                f"引擎 UI 字串：{report['dynamic_prompts']['matched_text_kinds']}/{report['dynamic_prompts']['total_text_kinds']} 種\n"
                f"翻譯 Dialog 字串：{report['dialog_resources']['translated_strings']} 個\n"
                f"Dialog 資源擴充：{report['dialog_resource_growth']} bytes\n"
                f"輸出大小：{report['output_size']} bytes\n"
                f"ACP／OEMCP 解析函式保持原樣：{report['resolver_unchanged']}\n"
                f"SHA-256：{report['output_sha256']}"
            )
            self.status.set("GBK 版 EXE 製作完成。")
            messagebox.showinfo("完成", f"已輸出 GBK 版 EXE：\n{path}")
        except (PatcherError, OSError, ValueError) as exc:
            self.status.set("修補失敗；原始 EXE 未修改。")
            self._append(f"[ERROR] {exc}")
            messagebox.showerror("修補失敗", str(exc))


if __name__ == "__main__":
    App().mainloop()
