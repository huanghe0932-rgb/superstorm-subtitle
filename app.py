"""Desktop preview for Superstorm Subtitle."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from superstorm_subtitle import __version__, convert, extract, render, save, transcript

BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent

BG = "#f5f5f0"
INK = "#172a2b"
ACCENT = "#106459"
MUTED = "#53696b"
FONT = "Microsoft YaHei UI"


class Studio:
    def __init__(self, root):
        self.root = root
        root.title(f"Superstorm Subtitle  ·  {__version__}")
        root.configure(bg=BG)
        root.minsize(700, 500)
        page = tk.Frame(root, bg=BG, padx=24, pady=18)
        page.pack(fill="both", expand=True)

        def row():
            block = tk.Frame(page, bg=BG)
            block.pack(fill="x", pady=4)
            return block

        def label(parent, text, size=10, color=INK, bold=False, **kwargs):
            widget = tk.Label(parent, text=text, bg=BG, fg=color,
                              font=(FONT, size, "bold" if bold else "normal"), **kwargs)
            widget.pack(side="left")
            return widget

        def button(parent, text, command, main=False):
            widget = tk.Button(parent, text=text, command=command, bd=0,
                               font=(FONT, 10, "bold"), cursor="hand2",
                               bg=ACCENT if main else "#dce7e1", fg="white" if main else ACCENT,
                               activebackground="#b9d4cb", padx=14, pady=6)
            widget.pack(side="right", padx=(8, 0))
            return widget

        title = row()
        label(title, "Superstorm Subtitle", 18, INK, True)
        button(title, "载入示例", self.demo)

        def choices(parent, variable, items, command):
            for value, text in items:
                tk.Radiobutton(parent, text=text, value=value, variable=variable,
                               bg=BG, fg=ACCENT, font=(FONT, 10, "bold"),
                               activebackground=BG, command=command).pack(side="left", padx=(0, 14))

        self.mode = tk.StringVar(value="clean")
        choices(row(), self.mode, [("clean", "合并清理"), ("extract", "字幕转文稿")],
                self.change_mode)
        self.sources = []
        for index, caption in enumerate(("主字幕", "第二语言")):
            bar = row()
            if index:
                self.secondary = bar
            label(bar, caption, width=8, anchor="w")
            button(bar, "选择文件", lambda i=index: self.choose(i))
            button(bar, "清除", lambda i=index: self.update_file(i, None))
            name = tk.StringVar(value="请选择 SRT / LRC" if not index else "可选")
            label(bar, "", color=MUTED, textvariable=name)
            self.sources.append((None, name))

        timing = self.timing = row()
        self.shift = tk.StringVar(value="0")
        self.limit = tk.StringVar()
        for title, var in [("偏移 (ms)  ", self.shift), ("     片长 (ms)  ", self.limit)]:
            label(timing, title)
            tk.Entry(timing, width=10, textvariable=var, font=("Consolas", 11),
                     relief="flat", fg=INK, bg="white").pack(side="left", ipady=5)
            var.trace_add("write", self.invalidate)
        button(timing, "更新预览", self.preview)
        self.lines = tk.StringVar(value="all")
        self.timeline = tk.BooleanVar(value=False)
        self.selection = row()
        choices(self.selection, self.lines, [("all", "保留全部"), ("first", "只取上行"),
                                             ("last", "只取下行")], self.preview)
        tk.Checkbutton(self.selection, text="预览时间码", variable=self.timeline, command=self.preview,
                       bg=BG, fg=MUTED, font=(FONT, 10)).pack(side="left")
        button(self.selection, "更新预览", self.preview)
        self.help_row = row()
        self.help = tk.StringVar()
        label(self.help_row, "", 9, MUTED, textvariable=self.help)
        self.body = ScrolledText(page, font=(FONT, 11), bg=INK, fg="#f7faf5", padx=16,
                                 pady=12, spacing1=2, height=11, width=76,
                                 bd=0, wrap="word", state="disabled")
        self.body.pack(fill="both", expand=True, pady=10)
        footer = row()
        self.status = tk.StringVar()
        label(footer, "", textvariable=self.status, color=ACCENT)
        self.export = button(footer, "另存为 SRT", self.download, True)
        self.txt = button(footer, "另存为 TXT", lambda: self.download(True), True)
        self.change_mode()

    def change_mode(self):
        if self.mode.get() == "extract":
            self.secondary.pack_forget()
            self.timing.pack_forget()
            self.selection.pack(before=self.help_row, fill="x", pady=4)
            self.txt.pack(side="right", padx=(8, 0))
            self.help.set("仅提取主字幕，保留原时间。按行序选取，单行和三行以上的段落会完整保留并提示复核。")
        else:
            self.selection.pack_forget()
            self.txt.pack_forget()
            for bar in (self.secondary, self.timing):
                bar.pack(before=self.help_row, fill="x", pady=4)
            self.help.set("同起点合并，重叠截短。正值延后，负值提前。片长留空时保留完整时间轴。")
        self.invalidate()

    def show(self, content):
        self.body.configure(state="normal")
        self.body.delete("1.0", "end")
        self.body.insert("1.0", content)
        self.body.configure(state="disabled")

    def invalidate(self, *_):
        self.result = None
        self.export.configure(state="disabled")
        self.txt.configure(state="disabled")
        self.show("选择主字幕或载入示例，再更新预览。" if self.mode.get() == "extract"
                  else "预览会显示完整的 SRT 时间轴。")
        self.status.set("本地处理  ·  原文件保持不变")

    def update_file(self, index, path):
        name = self.sources[index][1]
        self.sources[index] = path, name
        name.set(path.name if path else ("可选" if index else "请选择 SRT / LRC"))
        self.invalidate()

    def choose(self, index):
        source = filedialog.askopenfilename(filetypes=[("SRT / LRC", "*.srt *.lrc")])
        if source:
            self.update_file(index, Path(source))

    def demo(self):
        samples = BASE / "examples"
        if self.mode.get() == "extract":
            self.update_file(0, samples / "harbor.dual.srt")
            self.update_file(1, None)
        else:
            self.update_file(0, samples / "harbor.zh.lrc")
            self.update_file(1, samples / "harbor.en.srt")
        self.shift.set("0")
        self.limit.set("")
        self.preview()

    def preview(self):
        self.invalidate()
        extracting = self.mode.get() == "extract"
        files = [p for p, _ in self.sources if p]
        if not files or (extracting and not self.sources[0][0]):
            self.show("请先选择文件或载入示例。")
            return
        try:
            if extracting:
                res = extract(self.sources[0][0], self.lines.get())
            else:
                duration = self.limit.get().strip()
                res = convert(files, shift_ms=int(self.shift.get().strip() or 0),
                              duration_ms=int(duration) if duration else None)
        except (ValueError, OSError) as exc:
            self.show(f"请检查字幕文件及时间。\n\n{exc}")
            return
        self.result = res
        if extracting:
            plain = transcript(res.cues)
            if plain.strip():
                self.txt.configure(state="normal")
            content = render(res.cues) if self.timeline.get() else plain
            self.status.set(f"提取 {len(res.cues)} 段    提醒 {len(res.warnings)} 条")
        else:
            content = render(res.cues)
            self.status.set(f"{len(res.cues)} 段    去重 {res.duplicates} 行    "
                            f"截短重叠 {res.overlaps} 处    提醒 {len(res.warnings)} 条")
        prefix = "\n".join(res.warnings) + "\n\n" if res.warnings else ""
        self.show(prefix + content)
        self.export.configure(state="normal")

    def download(self, plain_text=False):
        if self.result is None:
            return
        if self.result.warnings and not messagebox.askyesno(
                "请检查预览", "请核对预览开头的提醒，提醒不会写入文件。继续保存吗？"):
            return
        ext, label = (".txt", "纯文本") if plain_text else (".srt", "SubRip")
        stem = "captions"
        if self.mode.get() == "extract":
            stem = f"{self.sources[0][0].stem}-{self.lines.get()}"
        path = filedialog.asksaveasfilename(defaultextension=ext, initialfile=stem + ext,
                                            filetypes=[(label, "*" + ext)], confirmoverwrite=False)
        if path:
            try:
                save(self.result, path, plain_text=plain_text)
            except FileExistsError:
                messagebox.showerror("已存在", "请选择一个新文件名，原文件未被修改。")
            except (OSError, ValueError) as exc:
                messagebox.showerror("保存失败", str(exc))
            else:
                self.status.set(f"已保存  ·  {Path(path).name}")


def self_test(root):
    root.withdraw()
    studio = Studio(root)
    studio.demo()
    if studio.result is None or studio.result.overlaps != 1 or studio.result.duplicates != 1:
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp)/"sample.srt"
        save(studio.result, output)
        expected = (BASE/"examples"/"harbor.dual.srt").read_text(encoding="utf-8-sig")
        if output.read_text(encoding="utf-8-sig") != expected:
            return 1
        studio.mode.set("extract")
        studio.change_mode()
        studio.lines.set("last")
        studio.demo()
        text = Path(tmp) / "sample.txt"
        save(studio.result, text, plain_text=True)
        english = "\n".join(block.splitlines()[-1] for block in expected.strip().split("\n\n"))
        if text.read_text(encoding="utf-8") != english or studio.body.get("1.0", "end-1c") != english:
            return 1
        studio.timeline.set(True)
        studio.lines.set("first")
        studio.preview()
        if studio.body.get("1.0", "end-1c") != render(studio.result.cues):
            return 1
        studio.mode.set("clean")
        studio.change_mode()
        if studio.result is not None or studio.txt.winfo_manager():
            return 1
    return 0


if __name__ == "__main__":
    window = tk.Tk()
    if sys.argv[1:] == ["--self-test"]:
        try:
            sys.exit(self_test(window))
        finally:
            window.destroy()
    Studio(window)
    window.mainloop()
