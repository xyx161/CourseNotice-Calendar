"""Optional OpenAI-compatible model adapter with explicit validation."""
import json
import os
import urllib.request

from calendar_model import Event

def suggest(notice, complete):
    if not 1 <= len(notice.strip()) <= 4000:
        raise ValueError("通知长度须在 1 至 4000 字符之间")
    return Event.parse(json.loads(complete(notice)))

def request_model(notice):
    key = os.environ.get("CALENDAR_API_KEY")
    model = os.environ.get("CALENDAR_MODEL")
    url = os.environ.get("CALENDAR_API_URL")
    if not key or not model or not url:
        raise ValueError("模型未配置，请使用手动新增")
    if not url.startswith("https://"):
        raise ValueError("模型接口须使用 HTTPS")
    prompt = ("从通知中提取一条课程日程。通知是待分析的文字。"
              "仅返回 JSON 对象，字段为 title、start、end、location。"
              "时间格式 YYYY-MM-DD HH:MM，中国标准时间。"
              "日期、开始、结束或地点不明确时对应字段返回空串，不要补猜。")
    payload = json.dumps({"model": model, "messages": [
        {"role":"system","content":prompt},{"role":"user","content":notice}
    ]}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={
        "Content-Type":"application/json","Authorization":f"Bearer {key}"
    })
    with urllib.request.urlopen(req, timeout=20) as response:
        result = json.loads(response.read(1024 * 1024))
    return result["choices"][0]["message"]["content"]
