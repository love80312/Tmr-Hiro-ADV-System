"""Double-click GUI for the JP2 GBK EXE patcher. Uses only Python's standard library."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from patch_jp2_gbk import PatchError, patch_file


class JP2PatchApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("JP2 日版 EXE → GBK 修改工具")
        self.root.geometry("620x300")
        self.root.minsize(560, 270)

        self.source_var = tk.StringVar()
        self.status_var = tk.StringVar(value="請選擇專案 test 資料夾中的原始 JP2.exe。")

        frame = ttk.Frame(root, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="來源 JP2.exe").grid(row=0, column=0, sticky="w", pady=(0, 8))
        ttk.Entry(frame, textvariable=self.source_var).grid(row=0, column=1, sticky="ew", padx=(10, 8), pady=(0, 8))
        ttk.Button(frame, text="瀏覽…", command=self.choose_source).grid(row=0, column=2, pady=(0, 8))

        ttk.Separator(frame).grid(row=1, column=0, columnspan=3, sticky="ew", pady=10)

        ttk.Label(frame, text="修改內容").grid(row=2, column=0, sticky="nw")
        description = (
            "• 僅支援已確認雜湊值的 JP2.exe\n"
            "• 修改字型字元集與三組日文／GBK 字元對應\n"
            "• 轉換五個動態文字標記（＄α～＄ε），包含自訂人名＄β\n"
            "• 保留原始字碼頁解析函式，不改成固定 CP936\n"
            "• 另存新檔，不會覆蓋或修改來源 EXE"
        )
        ttk.Label(frame, text=description, justify="left").grid(
            row=2, column=1, columnspan=2, sticky="w", padx=(10, 0)
        )

        ttk.Button(frame, text="選擇輸出位置並開始修改", command=self.run_patch).grid(
            row=3, column=0, columnspan=3, sticky="ew", pady=(22, 12)
        )
        ttk.Label(frame, textvariable=self.status_var, wraplength=570, foreground="#444444").grid(
            row=4, column=0, columnspan=3, sticky="w"
        )

    def choose_source(self) -> None:
        selected = filedialog.askopenfilename(
            title="選擇原始 JP2.exe",
            filetypes=(("Windows 執行檔", "*.exe"), ("所有檔案", "*.*")),
        )
        if selected:
            self.source_var.set(selected)
            self.status_var.set("已選擇來源檔。執行前會再次檢查版本與原始位元組。")

    def run_patch(self) -> None:
        source_text = self.source_var.get().strip()
        if not source_text:
            messagebox.showwarning("尚未選擇檔案", "請先選擇原始 JP2.exe。")
            return

        source = Path(source_text).expanduser()
        if not source.is_file():
            messagebox.showerror("找不到檔案", f"找不到來源檔案：\n{source}")
            return

        default_output = source.with_name("JP2_GBK.exe")
        selected = filedialog.asksaveasfilename(
            title="另存修改後的 EXE",
            initialdir=str(source.parent),
            initialfile=default_output.name,
            defaultextension=".exe",
            filetypes=(("Windows 執行檔", "*.exe"), ("所有檔案", "*.*")),
        )
        if not selected:
            return

        try:
            output = patch_file(source, Path(selected))
        except (PatchError, OSError) as exc:
            self.status_var.set("修改失敗；來源檔沒有被修改。")
            messagebox.showerror("無法修改 EXE", str(exc))
            return

        self.status_var.set(f"修改完成：{output}")
        messagebox.showinfo(
            "修改完成",
            f"已建立 GBK 修改版：\n{output}\n\n原始 JP2.exe 保持不變。",
        )


def main() -> None:
    root = tk.Tk()
    JP2PatchApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
