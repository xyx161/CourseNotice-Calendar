"""Calendar records shared by manual entry and model extraction."""
from dataclasses import dataclass
from datetime import datetime

FIELDS = {"title", "start", "end", "location"}

@dataclass(frozen=True)
class Event:
    title: str
    start: str
    end: str
    location: str

    @classmethod
    def parse(cls, values):
        if not isinstance(values, dict) or set(values) != FIELDS:
            raise ValueError("候选日程必须包含 title、start、end、location 四个字段")
        if any(not isinstance(value, str) for value in values.values()):
            raise ValueError("所有字段都必须是文本")
        text = {key: value.strip() for key, value in values.items()}
        for field, limit in (("title", 100), ("location", 200)):
            if not 1 <= len(text[field]) <= limit or any(ord(c) < 32 for c in text[field]):
                raise ValueError(f"{field} 长度无效或包含控制字符")
        for field in ("start", "end"):
            value = datetime.strptime(text[field], "%Y-%m-%d %H:%M")
            if value.strftime("%Y-%m-%d %H:%M") != text[field]:
                raise ValueError("时间格式须为 YYYY-MM-DD HH:MM")
        if text["end"] <= text["start"]:
            raise ValueError("结束时间必须晚于开始时间")
        return cls(**text)
