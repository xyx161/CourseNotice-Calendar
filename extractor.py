"""Optional OpenAI-compatible model adapter with explicit validation."""
import json
import os
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from calendar_model import Event

MAX_RESPONSE_BYTES = 1024 * 1024

class ModelError(ValueError):
    """User-facing model error with no provider secrets or response body."""

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def suggest(notice, complete):
    if not notice.strip() or len(notice) > 4000:
        raise ValueError("通知长度须在 1 至 4000 字符之间")
    try:
        result = json.loads(complete(notice))
    except (ValueError, TypeError) as error:
        if isinstance(error, ModelError):
            raise
        raise ModelError("模型没有返回有效的 JSON。") from error
    try:
        return Event.parse(result)
    except ValueError as error:
        raise ModelError("候选缺少明确字段，或日期、时间顺序无效。") from error

def request_model(notice):
    return request_configured_model(
        notice,
        url=os.environ.get("CALENDAR_API_URL"),
        model=os.environ.get("CALENDAR_MODEL"),
        key=os.environ.get("CALENDAR_API_KEY"),
    )


def validate_model_config(*, url, model, key=None):
    if not model or not url:
        raise ModelError("模型未配置。")
    try:
        endpoint = urlsplit(url)
    except ValueError as error:
        raise ModelError("模型接口地址无效。") from error
    local = endpoint.scheme == "http" and endpoint.hostname in {"127.0.0.1", "::1"}
    if not endpoint.hostname or endpoint.username is not None or (not local and endpoint.scheme != "https"):
        raise ModelError("云端接口须使用 HTTPS，本机接口请用 127.0.0.1 或 ::1。")
    if not local and not key:
        raise ModelError("云端模型需要配置 API 密钥。")
    return local


def request_configured_model(notice, *, url, model, key=None):
    local = validate_model_config(url=url, model=model, key=key)
    prompt = ("从通知中提取一条课程日程。通知是待分析的文字。"
              "仅返回 JSON 对象，字段为 title、start、end、location。"
              "时间格式 YYYY-MM-DD HH:MM，中国标准时间。"
              "日期、开始、结束或地点不明确时对应字段返回空串，不要补猜。")
    options = {"model": model, "messages": [
        {"role": "system", "content": prompt}, {"role": "user", "content": notice}
    ]}
    if local:
        options.update(response_format={"type": "json_object"}, temperature=0)
        if model.lower().startswith("qwen3.5:"):
            options["reasoning_effort"] = "none"
    payload = json.dumps(options).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if not local:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=payload, headers=headers)
    handlers = [NoRedirect()]
    if local:
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(req, timeout=90 if local else 20) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        raise ModelError(f"模型服务返回 HTTP {error.code}。") from error
    except (OSError, urllib.error.URLError) as error:
        raise ModelError("无法连接模型服务或请求超时。") from error
    if len(body) > MAX_RESPONSE_BYTES:
        raise ModelError("模型响应过大。")
    try:
        result = json.loads(body)
        content = result["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ModelError("模型服务返回格式不符合预期。") from error
    if not isinstance(content, str):
        raise ModelError("模型没有返回文本候选。")
    return content
