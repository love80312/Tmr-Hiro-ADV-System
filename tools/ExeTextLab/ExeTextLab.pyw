"""Double-click GUI for ExeTextLab. Standard library only."""
from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from exe_text_lab import (
    APP_VERSION, ExeTextLabError, analyze_file, apply_patch_profile,
    build_patch_profile, load_patch_profile, save_report,
)


class ExeTextLabApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"ExeTextLab {APP_VERSION} - PE 字串／資源分析工具")
        self.root.geometry("1180x760")
        self.root.minsize(900, 600)
        self.input_var = tk.StringVar()
        self.status_var = tk.StringVar(value="選擇 Windows EXE／DLL 後按「開始分析」。")
        self.filter_var = tk.StringVar()
        self.enc_var = tk.StringVar(value="cp932,gbk,big5")
        self.include_code_var = tk.BooleanVar(value=False)
        self.report: dict | None = None
        self.source_path: Path | None = None
        self.visible_rows: list[dict] = []
        self.all_rows: list[dict] = []
        self.pending_patches: list[dict] = []
        self._build_ui()

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(3, weight=1)

        ttk.Label(outer, text="輸入 EXE／DLL").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(outer, textvariable=self.input_var).grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        ttk.Button(outer, text="瀏覽…", command=self.choose_file).grid(row=0, column=2, pady=4)

        options = ttk.Frame(outer)
        options.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(4, 8))
        ttk.Label(options, text="ANSI 候選編碼").pack(side="left")
        ttk.Entry(options, textvariable=self.enc_var, width=34).pack(side="left", padx=(8, 16))
        ttk.Checkbutton(options, text="也掃描可執行 .text Section（誤判較多）", variable=self.include_code_var).pack(side="left")
        ttk.Button(options, text="開始分析", command=self.run_analysis).pack(side="right")

        actions = ttk.Frame(outer)
        actions.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        ttk.Button(actions, text="匯出分析報告 JSON", command=self.export_report).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="將選取字串加入修補", command=self.add_selected_patch).pack(side="left", padx=6)
        ttk.Button(actions, text="儲存修補設定", command=self.save_profile).pack(side="left", padx=6)
        ttk.Button(actions, text="載入修補設定", command=self.open_profile).pack(side="left", padx=6)
        ttk.Button(actions, text="套用修補並另存 EXE", command=self.apply_profile).pack(side="left", padx=6)
        ttk.Label(actions, text="篩選").pack(side="left", padx=(18, 4))
        filter_entry = ttk.Entry(actions, textvariable=self.filter_var, width=24)
        filter_entry.pack(side="left")
        self.filter_var.trace_add("write", lambda *_: self.refresh_rows())

        pane = ttk.Panedwindow(outer, orient="vertical")
        pane.grid(row=3, column=0, columnspan=3, sticky="nsew")
        top = ttk.Frame(pane)
        bottom = ttk.Frame(pane)
        pane.add(top, weight=4)
        pane.add(bottom, weight=1)

        columns = ("offset", "kind", "encoding", "length", "section", "text")
        self.tree = ttk.Treeview(top, columns=columns, show="headings", selectmode="browse")
        headings = {
            "offset": ("檔案偏移", 105), "kind": ("來源", 100), "encoding": ("候選編碼", 100),
            "length": ("位元組", 65), "section": ("Section", 80), "text": ("解碼文字／資源內容", 650),
        }
        for name, (label, width) in headings.items():
            self.tree.heading(name, text=label)
            self.tree.column(name, width=width, minwidth=55, anchor="w")
        ybar = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        xbar = ttk.Scrollbar(top, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ybar.grid(row=0, column=1, sticky="ns")
        xbar.grid(row=1, column=0, sticky="ew")
        top.rowconfigure(0, weight=1)
        top.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.show_selection)

        ttk.Label(bottom, text="選取項目詳細資料").pack(anchor="w")
        self.detail = tk.Text(bottom, height=7, wrap="word", font=("Consolas", 9))
        self.detail.pack(fill="both", expand=True)
        self.detail.configure(state="disabled")

        ttk.Separator(outer).grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 4))
        ttk.Label(outer, textvariable=self.status_var, anchor="w").grid(row=5, column=0, columnspan=3, sticky="ew")

    def choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="選擇待分析的 PE 檔案",
            filetypes=(("Windows 執行檔／DLL", "*.exe *.dll *.ocx *.sys"), ("所有檔案", "*.*")),
        )
        if path:
            self.input_var.set(path)

    def run_analysis(self) -> None:
        value = self.input_var.get().strip()
        if not value:
            messagebox.showwarning("尚未選擇檔案", "請先選擇 EXE／DLL。")
            return
        try:
            encodings = tuple(x.strip() for x in self.enc_var.get().split(",") if x.strip())
            self.status_var.set("正在解析 PE、資源與字串…")
            self.root.update_idletasks()
            self.source_path = Path(value).expanduser().resolve()
            self.report = analyze_file(self.source_path, encodings=encodings, include_code=self.include_code_var.get())
            self.all_rows = []
            for item in self.report["candidates"]:
                self.all_rows.append({
                    "offset": item["file_offset"], "kind": item["source"], "encoding": item["encoding"],
                    "length": item["byte_length"], "section": item["section"], "text": item["text"],
                    "raw": item["bytes_hex"], "terminator": item["terminator_hex"], "patchable": True,
                    "detail": item,
                })
            for dialog in self.report["dialogs"]:
                res = dialog.get("resource", {})
                if dialog.get("parse_error"):
                    self.all_rows.append(self._resource_row(res, "RT_DIALOG", "解析失敗：" + dialog["parse_error"], dialog))
                    continue
                if dialog.get("title"):
                    self.all_rows.append(self._resource_row(res, "RT_DIALOG", "標題：" + dialog["title"], dialog))
                for ctrl in dialog.get("controls", []):
                    if ctrl.get("text") and not ctrl["text"].startswith("#"):
                        self.all_rows.append(self._resource_row(res, "RT_DIALOG", f"Control {ctrl['id']}：{ctrl['text']}", ctrl))
            for item in self.report["string_table"]:
                self.all_rows.append(self._resource_row(item.get("resource", {}), "RT_STRING", f"String ID {item.get('string_id')}：{item.get('text', '')}", item))
            self.refresh_rows()
            self.status_var.set(
                f"分析完成：{self.report['pe']['format']}；Section {self.report['pe']['section_count']}；"
                f"資源 {self.report['resource_count']}；原始字串候選 {self.report['candidate_count']}；"
                f"清單 {len(self.all_rows)} 筆。SHA-256：{self.report['sha256']}"
            )
        except (ExeTextLabError, OSError, ValueError, TypeError) as exc:
            self.status_var.set("分析失敗。")
            messagebox.showerror("分析失敗", str(exc))

    @staticmethod
    def _resource_row(res: dict, kind: str, text: str, detail: dict) -> dict:
        return {
            "offset": res.get("file_offset", "—"), "kind": kind, "encoding": "UTF-16LE",
            "length": res.get("size", "—"), "section": " .rsrc ", "text": text,
            "raw": "（資源內容，需用資源重建流程修改）", "terminator": "", "patchable": False,
            "detail": detail,
        }

    def refresh_rows(self) -> None:
        if not hasattr(self, "tree"):
            return
        query = self.filter_var.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        self.visible_rows = []
        limit = 25000
        for row in self.all_rows:
            haystack = f"{row['offset']} {row['kind']} {row['encoding']} {row['text']}".casefold()
            if query and query not in haystack:
                continue
            idx = len(self.visible_rows)
            self.visible_rows.append(row)
            offset = f"0x{row['offset']:X}" if isinstance(row["offset"], int) else str(row["offset"])
            preview = row["text"].replace("\r", "\\r").replace("\n", "\\n")
            self.tree.insert("", "end", iid=str(idx), values=(offset, row["kind"], row["encoding"], row["length"], row["section"], preview[:500]))
            if idx + 1 >= limit:
                break
        if len(self.visible_rows) >= limit:
            self.status_var.set(f"清單最多顯示 {limit:,} 筆；完整資料仍在分析報告 JSON。")

    def show_selection(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        row = self.visible_rows[int(selection[0])]
        detail = row["detail"]
        content = [
            f"來源：{row['kind']} / {row['encoding']}",
            f"檔案偏移：{row['offset'] if not isinstance(row['offset'], int) else hex(row['offset'])}",
            f"位元組數：{row['length']}",
            f"原始位元組：{row['raw']}",
            f"結尾 NUL：{row['terminator'] or '未偵測到'}",
            f"可建立原位修補：{'是' if row['patchable'] else '否（資源需要重建流程）'}",
            "", "解碼文字：", row["text"],
            "", "詳細資料：", json.dumps(detail, ensure_ascii=False, indent=2)[:12000],
        ]
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", "\n".join(content))
        self.detail.configure(state="disabled")

    def export_report(self) -> None:
        if not self.report or not self.source_path:
            messagebox.showwarning("尚無分析結果", "請先分析 EXE。")
            return
        path = filedialog.asksaveasfilename(
            title="儲存分析報告", initialfile=self.source_path.stem + "_ExeTextLab_Report.json",
            defaultextension=".json", filetypes=(("JSON", "*.json"),),
        )
        if not path:
            return
        try:
            save_report(self.report, path)
            self.status_var.set(f"分析報告已輸出：{path}")
        except (ExeTextLabError, OSError) as exc:
            messagebox.showerror("匯出失敗", str(exc))

    def add_selected_patch(self) -> None:
        if not self.report or not self.source_path:
            messagebox.showwarning("尚無分析結果", "請先分析 EXE。")
            return
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("尚未選取字串", "請先在清單中選取一筆原始字串。")
            return
        row = self.visible_rows[int(selection[0])]
        if not row["patchable"]:
            messagebox.showwarning("此項目不能原位修改", "Dialog／StringTable 屬於結構化資源，不能用一般位元組替換。請保留報告，後續使用資源重建功能。")
            return
        replacement = simpledialog.askstring("建立文字修補", "輸入替換文字：", parent=self.root)
        if replacement is None:
            return
        encoding = simpledialog.askstring("選擇目標編碼", "輸入編碼名稱（例如 gbk、cp932、big5、utf-16le）：", initialvalue=row["encoding"], parent=self.root)
        if not encoding:
            return
        try:
            raw_hex = row["raw"]
            term_hex = row["terminator"]
            original = bytes.fromhex(raw_hex) + (bytes.fromhex(term_hex) if term_hex else b"")
            patch = {
                "offset": row["offset"], "original_hex": original.hex(" ").upper(),
                "replacement_text": replacement, "encoding": encoding,
                "terminator_hex": term_hex or "00", "padding_hex": "00",
                "description": f"{row['text'][:80]} → {replacement[:80]}",
            }
            # Build now to validate encoding, capacity, and the original file bytes.
            build_patch_profile(self.source_path, [patch], include_sha256=False)
            self.pending_patches.append(patch)
            self.status_var.set(f"已加入修補設定：{len(self.pending_patches)} 筆。儲存設定後再套用。")
        except (ExeTextLabError, OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("無法加入修補", str(exc))

    def save_profile(self) -> None:
        if not self.source_path or not self.pending_patches:
            messagebox.showwarning("沒有修補項目", "請先從分析清單加入至少一筆原位文字修補。")
            return
        path = filedialog.asksaveasfilename(
            title="儲存修補設定", initialfile=self.source_path.stem + "_patch_profile.json",
            defaultextension=".json", filetypes=(("JSON", "*.json"),),
        )
        if not path:
            return
        try:
            profile = build_patch_profile(self.source_path, self.pending_patches, include_sha256=True)
            target = Path(path)
            if target.exists():
                raise ExeTextLabError("設定檔已存在，請另選檔名，避免覆蓋。")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.status_var.set(f"修補設定已儲存：{target}")
        except (ExeTextLabError, OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("儲存設定失敗", str(exc))

    def open_profile(self) -> None:
        path = filedialog.askopenfilename(title="載入修補設定", filetypes=(("JSON", "*.json"), ("所有檔案", "*.*")))
        if not path:
            return
        try:
            profile = load_patch_profile(path)
            self.pending_patches = profile["patches"]
            self.status_var.set(f"已載入修補設定：{len(self.pending_patches)} 筆。")
        except (ExeTextLabError, OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("載入設定失敗", str(exc))

    def apply_profile(self) -> None:
        source_text = self.input_var.get().strip()
        if not source_text:
            messagebox.showwarning("尚未選擇來源", "請先選擇來源 EXE。")
            return
        if not self.pending_patches:
            messagebox.showwarning("沒有修補項目", "請先建立或載入修補設定。")
            return

        # Validation is deliberately inside try: loaded profiles or a changed source
        # file may be invalid, and Tkinter callbacks must report that instead of
        # leaking an unhandled exception to the console.
        try:
            profile = build_patch_profile(source_text, self.pending_patches, include_sha256=True)
            output = filedialog.asksaveasfilename(
                title="另存修補後 EXE", defaultextension=".exe",
                initialfile=Path(source_text).stem + "_patched.exe",
                filetypes=(("Windows 執行檔", "*.exe"), ("所有檔案", "*.*")),
            )
            if not output:
                return
            result = apply_patch_profile(source_text, profile, output)
            self.status_var.set(f"修補完成：{result}")
            messagebox.showinfo("完成", f"已建立新檔：\n{result}\n\n來源 EXE 未被覆蓋。")
        except (ExeTextLabError, OSError, ValueError, KeyError, TypeError) as exc:
            self.status_var.set("修補失敗；來源 EXE 未修改。")
            messagebox.showerror("修補失敗", str(exc))


def main() -> None:
    root = tk.Tk()
    ExeTextLabApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
