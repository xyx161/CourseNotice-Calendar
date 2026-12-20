"""Windows desktop interface for the course notice calendar."""
import os
import sqlite3
import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from calendar_model import Event
from extractor import request_model, suggest
from ics import export
from storage import Calendar


FIELDS = (
    ("title", "课程名称", 230),
    ("start", "开始时间", 155),
    ("end", "结束时间", 155),
    ("location", "地点", 180),
)


class CalendarWindow:
    def __init__(self, root, calendar, complete=request_model):
        self.root = root
        self.calendar = calendar
        self.complete = complete
        self.executor = ThreadPoolExecutor(max_workers=1)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.title("课程群通知转日程")
        root.geometry("880x660")
        root.minsize(690, 560)
        root.option_add("*Font", ("Microsoft YaHei UI", 10))

        page = ttk.Frame(root, padding=20)
        page.pack(fill="both", expand=True)
        ttk.Label(page, text="课程群通知转日程", font=("Microsoft YaHei UI", 19, "bold")).pack(anchor="w")
        ttk.Label(page, text="粘贴通知后提取，或在下面手动填写。").pack(anchor="w", pady=(6, 4))
        self.notice = tk.Text(page, height=5, wrap="word", undo=True, padx=8, pady=6)
        self.notice.pack(fill="x")
        self.extract_button = ttk.Button(page, text="从通知提取", command=self.extract)
        self.extract_button.pack(anchor="w", pady=(7, 10))

        form = ttk.LabelFrame(page, text="核对日程", padding=10)
        form.pack(fill="x")
        self.fields = {}
        for index, (name, label, _) in enumerate(FIELDS):
            row, col = divmod(index, 2)
            col *= 2
            ttk.Label(form, text=label).grid(row=row, column=col, padx=(0, 8), pady=4, sticky="w")
            entry = ttk.Entry(form)
            entry.grid(row=row, column=col + 1, padx=(0, 10), pady=4, sticky="ew")
            form.columnconfigure(col + 1, weight=1)
            self.fields[name] = entry

        actions = ttk.Frame(form)
        actions.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(8, 0))
        self.save_button = ttk.Button(actions, text="保存日程", command=self.save)
        self.save_button.pack(side="left")
        self.clear_button = ttk.Button(actions, text="清空表单", command=self.clear)
        self.clear_button.pack(side="left", padx=6)
        ttk.Label(actions, text="北京时间，格式 YYYY-MM-DD HH:MM").pack(side="right")

        list_header = ttk.Frame(page)
        list_header.pack(fill="x", pady=(12, 5))
        ttk.Label(list_header, text="已保存的日程").pack(side="left")
        ttk.Button(list_header, text="导出 .ics", command=self.export).pack(side="right")
        list_frame = ttk.Frame(page)
        list_frame.pack(fill="both", expand=True)
        self.events = ttk.Treeview(list_frame, columns=list(self.fields), show="headings", height=5)
        for name, label, width in FIELDS:
            self.events.heading(name, text=label)
            self.events.column(name, width=width, minwidth=90)
        scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.events.yview)
        self.events.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.events.pack(side="left", fill="both", expand=True)
        self.status = tk.StringVar()
        ttk.Label(page, textvariable=self.status).pack(anchor="w", pady=(8, 0))
        self.refresh()
        self.notice.focus_set()

    def refresh(self):
        events = self.calendar.list()
        for item in self.events.get_children():
            self.events.delete(item)
        for event in events:
            self.events.insert("", "end", values=(event.title, event.start, event.end, event.location))
        self.status.set(f"已保存 {len(events)} 条日程")

    def clear(self):
        for entry in self.fields.values():
            entry.delete(0, tk.END)
        self.status.set("可以手动填写一条新日程。")

    def extract(self):
        notice = self.notice.get("1.0", "end-1c")
        if not notice.strip():
            self.status.set("请先粘贴课程通知。")
            self.notice.focus_set()
            return
        if any(entry.get().strip() for entry in self.fields.values()):
            if not messagebox.askyesno("替换表单", "要用模型结果替换当前表单吗？", parent=self.root):
                return
        self.set_extracting(True)
        self.status.set("正在用本机模型提取日程…")
        job = self.executor.submit(suggest, notice, self.complete)
        self.root.after(100, self.finish_extraction, job)

    def set_extracting(self, active):
        state = "disabled" if active else "!disabled"
        for control in (self.extract_button, self.save_button, self.clear_button, *self.fields.values()):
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
        self.status.set("请核对候选日程，再点击保存。")

    def save(self):
        try:
            event = Event.parse({name: entry.get() for name, entry in self.fields.items()})
            added = self.calendar.add(event)
            self.refresh()
        except (ValueError, OSError, sqlite3.Error) as error:
            messagebox.showerror("保存失败", str(error), parent=self.root)
            return
        if added:
            self.clear()
        self.status.set("日程已保存。" if added else "这条日程已经存在。")

    def export(self):
        target = filedialog.asksaveasfilename(
            parent=self.root, title="导出日历", defaultextension=".ics",
            initialfile="courses.ics", filetypes=[("iCalendar", "*.ics")],
        )
        if not target:
            return
        try:
            content = export(self.calendar.list()).encode("utf-8")
            with Path(target).open("xb") as file:
                file.write(content)
        except FileExistsError:
            self.status.set("文件已存在，请选择一个新文件名。")
        except (OSError, sqlite3.Error) as error:
            messagebox.showerror("导出失败", str(error), parent=self.root)
        else:
            self.status.set(f"已导出 {Path(target).name}")

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main():
    os.environ["CALENDAR_API_URL"] = "http://127.0.0.1:11434/v1/chat/completions"
    os.environ["CALENDAR_MODEL"] = "qwen3.5:2b"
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
