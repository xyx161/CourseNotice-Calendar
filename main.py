"""Command line interface for the course notice calendar."""
import argparse
import os
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

from calendar_model import Event
from extractor import ModelError, request_model, suggest
from ics import export
from storage import Calendar

def format_event(e):
    return f"{e.start} – {e.end} | {e.title} | {e.location}"

def review_candidate(event, prompt):
    labels = {"title": "课程名", "start": "开始时间", "end": "结束时间", "location": "地点"}
    while True:
        print(format_event(event))
        choice = prompt("看一下这条日程。输入 y 保存、e 修改，或 n 取消：").strip().lower()
        if choice == "y":
            return event
        if choice in ("n", ""):
            return None
        if choice != "e":
            print("请输入 y、e 或 n。")
            continue
        values = asdict(event)
        for field, label in labels.items():
            value = prompt(f"{label} [{values[field]}]（回车保留）：").strip()
            if value:
                values[field] = value
        try:
            event = Event.parse(values)
        except ValueError as error:
            print(f"修改未应用：{error}")


def main(argv=None, complete=request_model, confirm=input):
    parser = argparse.ArgumentParser(description="课程群通知转日程")
    parser.add_argument("--db", default=os.environ.get("CALENDAR_DB", ".calendar/events.db"))
    commands = parser.add_subparsers(dest="command", required=True)
    form = commands.add_parser("add", help="手动新增日程")
    for key in ("title", "start", "end", "location"):
        form.add_argument("--"+key, required=True)
    commands.add_parser("list", help="查看日程")
    convert = commands.add_parser("suggest", help="从通知中提取日程，核对后保存")
    convert.add_argument("--file", type=Path, required=True)
    calendar_file = commands.add_parser("export", help="导出 .ics")
    calendar_file.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        cal = Calendar(args.db)
        if args.command == "add":
            event = Event.parse({k:getattr(args,k) for k in ("title","start","end","location")})
            print("已保存" if cal.add(event) else "日程已存在")
        elif args.command == "list":
            events = cal.list()
            if not events:
                print("暂无日程")
            for event in events:
                print(format_event(event))
        elif args.command == "export":
            with args.output.open("xb") as file:
                file.write(export(cal.list()).encode("utf-8"))
            print(args.output)
        else:
            with args.file.open(encoding="utf-8-sig") as file:
                event = suggest(file.read(4001), complete)
            accepted = review_candidate(event, confirm)
            if accepted is None:
                print("已取消")
            else:
                print("已保存" if cal.add(accepted) else "日程已存在")
    except EOFError:
        print("输入已结束，未保存候选日程。", file=sys.stderr)
        return 1
    except ModelError as error:
        print(f"{error}可用 add 手动新增。", file=sys.stderr)
        return 1
    except (ValueError, OSError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
