"""Export local China-time events as UTC calendar entries."""
import hashlib
from datetime import datetime, timedelta, timezone

UTC_PLUS_EIGHT = timezone(timedelta(hours=8))

def utc_stamp(value):
    local = datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=UTC_PLUS_EIGHT)
    return local.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

def escaped(value):
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")

def fold(line):
    chunks = [""]
    for char in line:
        if len((chunks[-1] + char).encode("utf-8")) > 75:
            chunks.append(" ")
        chunks[-1] += char
    return "\r\n".join(chunks)

def export(events):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Course Notice Calendar//ZH", "CALSCALE:GREGORIAN"]
    created = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for e in events:
        key = "\n".join((e.title, e.start, e.end, e.location))
        uid = hashlib.sha256(key.encode("utf-8")).hexdigest()
        lines.extend(["BEGIN:VEVENT", f"UID:{uid}@course-notice-calendar",
                      f"DTSTAMP:{created}", f"DTSTART:{utc_stamp(e.start)}",
                      f"DTEND:{utc_stamp(e.end)}", f"SUMMARY:{escaped(e.title)}",
                      f"LOCATION:{escaped(e.location)}", "END:VEVENT"])
    return "\r\n".join(map(fold, lines + ["END:VCALENDAR"])) + "\r\n"
