"""Command line interface for the course notice calendar."""
import argparse
import json
import os
import sys
from pathlib import Path

from calendar_model import Event
from extractor import request_model, suggest
from ics import export
from storage import Calendar

def format_event(e):
    return f"{e.start} – {e.end} | {e.title} | {e.location}"

def main(argv=None, complete=request_model, confirm=input):
    parser = argparse.ArgumentParser(description="课程群通知转日程")
    parser.add_argument("--db", default=os.environ.get("CALENDAR_DB", ".calendar/events.db"))
    commands = parser.add_subparsers(dest="command", required=True)
    form = commands.add_parser("add", help="手动新增日程")
    for key in ("title", "start", "end", "location"):
        form.add_argument("--"+key, required=True)
    commands.add_parser("list", help="查看日程")
    convert = commands.add_parser("suggest", help="发送通知给已配置的模型并确认候选")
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
            for event in cal.list():
                print(format_event(event))
        elif args.command == "export":
            with args.output.open("xb") as file:
                file.write(export(cal.list()).encode("utf-8"))
            print(args.output)
        else:
            with args.file.open(encoding="utf-8-sig") as file:
                event = suggest(file.read(4001), complete)
            print(format_event(event))
            if confirm("确认保存？输入 y：").strip().lower() == "y":
                print("已保存" if cal.add(event) else "日程已存在")
            else:
                print("已取消")
    except (ValueError, OSError, EOFError, KeyError, IndexError, TypeError) as error:
        if args.command == "suggest":
            print("提取失败或字段不完整，可用 add 手动新增。", file=sys.stderr)
        else:
            print(str(error), file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
