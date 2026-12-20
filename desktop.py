"""Windows desktop interface for the course notice calendar."""
import os
import sqlite3
import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from calendar_model import Event
from extractor import request_configured_model, suggest, suggest_screenshot, validate_model_config
from ics import export
from schedule_image import render_png
from storage import Calendar


FIELDS = (
    ("title", "课程名称", 230),
    ("start", "开始时间", 155),
    ("end", "结束时间", 155),
    ("location", "地点", 180),
)


LOCAL_MODEL = {"url": "http://127.0.0.1:11434/v1/chat/completions", "model": "qwen3.5:2b"}


def style_window(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Microsoft YaHei UI", 10))
    style.configure("TFrame", background="#eef2f5")
    style.configure("Surface.TFrame", background="#ffffff")
    style.configure("TLabel", background="#eef2f5", foreground="#172a3d")
    style.configure("Surface.TLabel", background="#ffffff")
    style.configure("Heading.TLabel", background="#ffffff", font=("Microsoft YaHei UI", 12, "bold"))
    style.configure("FlowTitle.TLabel", background="#ffffff", foreground="#172a3d",
                    font=("Microsoft YaHei UI", 20, "bold"))
    style.configure("FlowMuted.TLabel", background="#ffffff", foreground="#4d6174")
    style.configure("Surface.TRadiobutton", background="#ffffff", foreground="#172a3d", padding=(0, 4))
    style.configure("Title.TLabel", font=("Microsoft YaHei UI", 19, "bold"))
    style.configure("Muted.TLabel", foreground="#4d6174")
    style.configure("TButton", padding=(12, 7), foreground="#21384a", background="#e4ebf0",
                    bordercolor="#bdcbd5", focuscolor="#14756a")
    style.map("TButton", background=[("active", "#d2e0e9")])
    style.configure("Primary.TButton", foreground="#ffffff", background="#11675d", bordercolor="#11675d")
    style.map("Primary.TButton",
              background=[("disabled", "#dce5e6"), ("active", "#0b5048")],
              foreground=[("disabled", "#536970")])
    style.configure("TEntry", padding=(7, 6), fieldbackground="#ffffff", bordercolor="#b8cad5")
    style.map("TEntry", bordercolor=[("focus", "#14756a")])
    style.configure("Treeview", rowheight=34, background="#ffffff", fieldbackground="#ffffff",
                    foreground="#172a3d", borderwidth=0)
    style.configure("Treeview.Heading", padding=(9, 8), background="#e4ebf0",
                    foreground="#233a4d", font=("Microsoft YaHei UI", 10, "bold"))
    style.map("Treeview", background=[("selected", "#d4ece8")],
              foreground=[("selected", "#153c36")])
    style.configure("TRadiobutton", background="#eef2f5", foreground="#172a3d")
    root.configure(background="#eef2f5")


class CalendarWindow:
    def __init__(self, root, calendar, complete=None):
        self.root = root
        self.calendar = calendar
        self.complete = complete
        self.model_config = LOCAL_MODEL.copy()
        self.cloud_config = {"url": "", "model": ""}
        self.use_cloud = False
        self.executor = ThreadPoolExecutor(max_workers=1)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.title("课程群通知转日程")
        root.geometry("1040x700")
        root.minsize(820, 650)
        style_window(root)

        page = ttk.Frame(root, padding=(24, 20))
        self.workspace = page
        self.flow_page = None
        header = ttk.Frame(page)
        header.pack(fill="x", pady=(0, 18))
        ttk.Label(header, text="课程群通知转日程", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self.model_label = tk.StringVar(value="模型：本机 Ollama · qwen3.5:2b")
        ttk.Label(header, textvariable=self.model_label, style="Muted.TLabel",
                  width=35, anchor="e").grid(row=0, column=1, padx=(10, 12), sticky="e")
        ttk.Button(header, text="模型设置", command=self.configure_model).grid(row=0, column=2)
        header.columnconfigure(0, weight=1)

        editor = ttk.Frame(page, style="Surface.TFrame", padding=16)
        editor.pack(fill="x", pady=(0, 20))
        editor.columnconfigure(0, weight=5, uniform="editor")
        editor.columnconfigure(2, weight=6, uniform="editor")

        notice_panel = ttk.Frame(editor, style="Surface.TFrame")
        notice_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        ttk.Label(notice_panel, text="课程通知", style="Heading.TLabel").pack(anchor="w", pady=(0, 8))
        notice_box = ttk.Frame(notice_panel, style="Surface.TFrame")
        notice_box.pack(fill="both", expand=True)
        self.notice = tk.Text(notice_box, height=6, width=24, wrap="word", undo=True, padx=10, pady=8,
                              font=("Microsoft YaHei UI", 10), foreground="#172a3d", background="#f7f9fb",
                              insertbackground="#172a3d", highlightthickness=1, highlightcolor="#14756a",
                              highlightbackground="#b8cad5", relief="flat")
        notice_scroll = ttk.Scrollbar(notice_box, orient="vertical", command=self.notice.yview)
        self.notice.configure(yscrollcommand=notice_scroll.set)
        notice_scroll.pack(side="right", fill="y")
        self.notice.pack(side="left", fill="both", expand=True)
        notice_actions = ttk.Frame(notice_panel, style="Surface.TFrame")
        notice_actions.pack(fill="x", pady=(8, 0))
        self.extract_button = ttk.Button(notice_actions, text="提取文字", command=self.extract)
        self.extract_button.pack(side="left")
        self.screenshot_button = ttk.Button(notice_actions, text="选择截图", command=self.extract_screenshot)
        self.screenshot_button.pack(side="left", padx=8)
        ttk.Separator(editor, orient="vertical").grid(row=0, column=1, sticky="ns")

        form = ttk.Frame(editor, style="Surface.TFrame")
        form.grid(row=0, column=2, sticky="nsew", padx=(16, 0))
        ttk.Label(form, text="核对日程", style="Heading.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.fields = {}
        for index, (name, label, _) in enumerate((FIELDS[0], FIELDS[3], FIELDS[1], FIELDS[2])):
            row, col = divmod(index, 2)
            row = 1 + row * 2
            padding = (0, 10) if col == 0 else 0
            ttk.Label(form, text=label, style="Surface.TLabel").grid(
                row=row, column=col, padx=padding, pady=(4, 3), sticky="w"
            )
            entry = ttk.Entry(form, width=13)
            entry.grid(row=row + 1, column=col, padx=padding, sticky="ew")
            form.columnconfigure(col, weight=1, uniform="fields")
            self.fields[name] = entry

        ttk.Label(form, text="北京时间 · YYYY-MM-DD HH:MM", style="Surface.TLabel").grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )
        actions = ttk.Frame(form, style="Surface.TFrame")
        actions.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.save_button = ttk.Button(actions, text="保存日程", style="Primary.TButton", command=self.save)
        self.save_button.pack(side="left")
        self.clear_button = ttk.Button(actions, text="清空表单", command=self.clear)
        self.clear_button.pack(side="left", padx=8)
        self.download_button = ttk.Button(actions, text="导出这条日程", command=self.download_candidate)
        self.download_button.pack(side="left")

        list_header = ttk.Frame(page)
        list_header.pack(fill="x", pady=(0, 8))
        ttk.Label(list_header, text="已保存的日程", font=("Microsoft YaHei UI", 12, "bold")).pack(side="left")
        ttk.Button(list_header, text="导出列表", command=self.export).pack(side="right")
        list_frame = ttk.Frame(page, style="Surface.TFrame")
        list_frame.pack(fill="both", expand=True)
        self.events = ttk.Treeview(list_frame, columns=[name for name, _, _ in FIELDS],
                                   show="headings", height=5)
        for name, label, width in FIELDS:
            self.events.heading(name, text=label, anchor="w")
            self.events.column(name, width=width, minwidth=90)
        self.events.tag_configure("alternate", background="#f3f7fa")
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.events.yview)
        self.events.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.events.pack(side="left", fill="both", expand=True)
        self.status = tk.StringVar()
        ttk.Label(page, textvariable=self.status, style="Muted.TLabel").pack(anchor="w", pady=(10, 0))
        self.refresh()
        self.configure_model(first_run=True)

    def show_workspace(self):
        if self.flow_page is not None:
            self.flow_page.destroy()
            self.flow_page = None
        self.workspace.pack(fill="both", expand=True)
        self.notice.focus_set()

    def open_flow_page(self, title, description):
        if self.flow_page is not None:
            self.flow_page.destroy()
        self.workspace.pack_forget()
        self.flow_page = ttk.Frame(self.root, padding=24)
        self.flow_page.pack(fill="both", expand=True)
        frame = ttk.Frame(self.flow_page, padding=(28, 24), style="Surface.TFrame")
        frame.pack(expand=True)
        ttk.Label(frame, text=title, style="FlowTitle.TLabel").pack(anchor="w")
        ttk.Label(frame, text=description, style="FlowMuted.TLabel").pack(anchor="w", pady=(4, 18))
        return frame

    def configure_model(self, first_run=False):
        frame = self.open_flow_page("选择模型", "设置提取文字和截图时使用的模型。")
        mode = tk.BooleanVar(frame, value=self.use_cloud)
        choices = ttk.Frame(frame, style="Surface.TFrame")
        choices.pack(fill="x")

        details = ttk.Frame(frame, style="Surface.TFrame", padding=(0, 8, 0, 0))
        fields = {}
        for row, (name, label) in enumerate(
            (("url", "完整 HTTPS 接口地址"), ("model", "模型名称"), ("key", "API 密钥"))
        ):
            ttk.Label(details, text=label, style="Surface.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 12), pady=4)
            initial = os.environ.get("CALENDAR_API_KEY", "") if name == "key" else self.cloud_config[name]
            value = tk.StringVar(details, value=initial)
            entry = ttk.Entry(details, textvariable=value, width=42, show="•" if name == "key" else "")
            entry.grid(row=row, column=1, sticky="ew")
            fields[name] = value
        details.columnconfigure(1, weight=1)

        note = tk.StringVar(frame)
        help_row = ttk.Label(frame, textvariable=note, style="FlowMuted.TLabel", wraplength=470)
        help_row.pack(fill="x", pady=(4, 14))

        def update_fields():
            if mode.get():
                details.pack(fill="x", before=help_row)
                note.set("通知会发送到你设置的服务。密钥仅在本次运行期间保留。")
            else:
                details.pack_forget()
                note.set("使用这台电脑上的 Qwen3.5 2B，无需密钥。未启动 Ollama 时仍可手动添加日程。")

        def apply():
            if mode.get():
                settings = {name: value.get().strip() for name, value in fields.items()}
                try:
                    if validate_model_config(**settings):
                        raise ValueError("云端接口须使用 HTTPS。")
                except ValueError as error:
                    messagebox.showerror("请检查模型设置", str(error), parent=self.root)
                    return
                os.environ["CALENDAR_API_KEY"] = settings.pop("key")
                self.cloud_config = settings
                self.model_config = settings
                self.model_label.set(f"云端 API · {settings['model']}")
            else:
                self.model_config = LOCAL_MODEL.copy()
                self.model_label.set("本机 Ollama · qwen3.5:2b")
            self.use_cloud = mode.get()
            self.show_workspace()

        local = ttk.Radiobutton(choices, text="本机 Ollama", variable=mode,
                                value=False, command=update_fields, style="Surface.TRadiobutton")
        local.pack(anchor="w", pady=3)
        ttk.Radiobutton(choices, text="云端 API", variable=mode, value=True,
                        command=update_fields, style="Surface.TRadiobutton").pack(anchor="w", pady=3)
        actions = ttk.Frame(frame, style="Surface.TFrame")
        actions.pack(fill="x")
        if not first_run:
            ttk.Button(actions, text="返回日程", command=self.show_workspace).pack(side="left")
        ttk.Button(actions, text="进入日程", style="Primary.TButton", command=apply).pack(side="right")
        update_fields()
        local.focus_set()

    def refresh(self):
        events = self.calendar.list()
        for item in self.events.get_children():
            self.events.delete(item)
        for index, event in enumerate(events):
            self.events.insert("", "end", values=(event.title, event.start, event.end, event.location),
                               tags=("alternate",) if index % 2 else ())
        self.status.set(f"已保存 {len(events)} 条日程" if events else "暂无日程。粘贴通知提取，或直接填写并保存。")

    def clear(self):
        for entry in self.fields.values():
            entry.delete(0, tk.END)
        self.status.set("可以手动填写一条新日程。")

    def request_settings(self):
        settings = self.model_config.copy()
        if self.use_cloud:
            settings["key"] = os.environ.get("CALENDAR_API_KEY")
        return settings

    def extract(self):
        notice = self.notice.get("1.0", "end-1c")
        if not notice.strip():
            self.status.set("请先粘贴课程通知。")
            self.notice.focus_set()
            return
        complete = self.complete or partial(request_configured_model, **self.request_settings())
        self.start_extraction(suggest, notice, complete)

    def extract_screenshot(self):
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择课程群截图",
            filetypes=[("PNG / JPEG 截图", "*.png *.jpg *.jpeg")],
        )
        if not path:
            return
        if self.use_cloud and not messagebox.askyesno(
            "发送截图到云端",
            "截图会发送给你配置的云端模型服务。是否继续？",
            parent=self.root,
        ):
            return
        self.start_extraction(partial(suggest_screenshot, **self.request_settings()), Path(path))

    def start_extraction(self, operation, *args):
        if any(entry.get().strip() for entry in self.fields.values()):
            if not messagebox.askyesno("替换表单", "要用模型结果替换当前表单吗？", parent=self.root):
                return
        self.set_extracting(True)
        self.status.set("正在提取日程，请稍候…")
        job = self.executor.submit(operation, *args)
        self.root.after(100, self.finish_extraction, job)

    def set_extracting(self, active):
        state = "disabled" if active else "!disabled"
        controls = (self.extract_button, self.screenshot_button, self.save_button,
                    self.clear_button, self.download_button, *self.fields.values())
        for control in controls:
            control.state([state])

    def finish_extraction(self, job):
        if not job.done():
            self.root.after(100, self.finish_extraction, job)
            return
        self.set_extracting(False)
        try:
            candidate = job.result()
        except ValueError as error:
            self.status.set(f"{error}可手动填写日程。")
            return
        for name, entry in self.fields.items():
            entry.delete(0, tk.END)
            entry.insert(0, getattr(candidate, name))
        self.status.set("请核对候选日程，然后保存或导出。")

    def save(self):
        try:
            event = self.current_event()
            added = self.calendar.add(event)
            self.refresh()
        except (ValueError, OSError, sqlite3.Error) as error:
            messagebox.showerror("保存失败", str(error), parent=self.root)
            return
        if added:
            self.clear()
        self.status.set("日程已保存。" if added else "这条日程已经存在。")

    def current_event(self):
        return Event.parse({name: entry.get() for name, entry in self.fields.items()})

    def download_candidate(self):
        try:
            event = self.current_event()
        except ValueError:
            self.status.set("请先提取或填写完整日程，并检查日期和时间。")
            return
        self.choose_export([event], "course")

    def export(self):
        try:
            events = self.calendar.list()
        except sqlite3.Error as error:
            messagebox.showerror("读取日程失败", str(error), parent=self.root)
            return
        if not events:
            self.status.set("暂无可导出的日程。")
            return
        self.choose_export(events, "courses")

    def choose_export(self, events, filename):
        frame = self.open_flow_page("导出日程", f"将导出 {len(events)} 条日程。请选择文件格式。")
        selected = tk.StringVar(frame, value="png")
        for value, label, detail in (
            ("png", "PNG 表格图片", "适合直接查看、发送给同学或放进报告。"),
            ("ics", "ICS 日历文件", "适合导入 Outlook、苹果日历或 Google 日历。"),
        ):
            ttk.Radiobutton(frame, text=label, value=value, variable=selected,
                            style="Surface.TRadiobutton").pack(anchor="w", pady=(4, 0))
            ttk.Label(frame, text=detail, style="FlowMuted.TLabel").pack(anchor="w", padx=22, pady=(2, 8))

        preview = ttk.Treeview(frame, columns=[key for key, _, _ in FIELDS],
                               show="headings", height=min(3, len(events)), takefocus=False)
        for key, label, width in FIELDS:
            preview.heading(key, text=label, anchor="w")
            preview.column(key, width=min(width, 165), minwidth=90)
        for event in events[:3]:
            preview.insert("", "end", values=tuple(getattr(event, key) for key, _, _ in FIELDS))
        preview.pack(fill="x", pady=12)
        actions = ttk.Frame(frame, style="Surface.TFrame")
        actions.pack(fill="x")
        ttk.Button(actions, text="返回日程", command=self.show_workspace).pack(side="left")
        save = ttk.Button(actions, text="选择保存位置", style="Primary.TButton",
                          command=lambda: self.write_export(events, filename, selected.get()))
        save.pack(side="right")
        save.focus_set()

    def write_export(self, events, filename, extension):
        label = "PNG 表格图片" if extension == "png" else "ICS 日历文件"
        target = filedialog.asksaveasfilename(
            parent=self.root, title="选择保存位置", defaultextension=f".{extension}",
            initialfile=f"{filename}.{extension}", filetypes=[(label, f"*.{extension}")],
            confirmoverwrite=False,
        )
        if not target:
            return
        path = Path(target)
        try:
            if path.suffix.lower() != f".{extension}":
                raise ValueError(f"文件名请使用 .{extension} 后缀。")
            content = render_png(events) if extension == "png" else export(events).encode("utf-8")
            with path.open("xb") as file:
                file.write(content)
        except FileExistsError:
            messagebox.showerror("文件已存在", "请选择一个新文件名。", parent=self.root)
        except (ValueError, OSError) as error:
            messagebox.showerror("导出失败", str(error), parent=self.root)
        else:
            self.show_workspace()
            self.status.set(f"已导出 {path.name}")

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main():
    root = tk.Tk()
    app_path = Path(sys.executable if getattr(sys, "frozen", False) else __file__)
    database = os.environ.get("CALENDAR_DB") or app_path.resolve().parent / ".calendar" / "events.db"
    try:
        CalendarWindow(root, Calendar(database))
    except (OSError, sqlite3.Error) as error:
        messagebox.showerror("无法打开日程", str(error), parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
