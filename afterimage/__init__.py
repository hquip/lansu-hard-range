"""Afterimage business desk. Shared HTTP adapter for the range and local practice."""
import json
import os
import re
import secrets
import threading
from collections import OrderedDict
from pathlib import Path

from . import business, review

ROOT = Path(__file__).parent
BASE = "/api/afterimage"
ASSETS = {
    "/afterimage/": ("desk.html", "text/html"),
    "/afterimage/desk.js": ("desk.js", "text/javascript"),
    "/afterimage/desk.css": ("desk.css", "text/css"),
    "/afterimage/mark.svg": ("mark.svg", "image/svg+xml"),
}
SCHEMA = {"resume": {"case": "string"}, **business.SCHEMA}
MAX_BODY = 4096
MAX_CASES = 128
INSTANCE = secrets.token_hex(8)
CASES = OrderedDict()
LOCK = threading.Lock()


def target_for(value):
    if value is None:
        return None
    if not re.fullmatch(r"[1-9]|[12][0-9]|3[0-6]", value):
        raise ValueError("LAB_TOPIC must be a single integer from 1 to 36")
    return review.Target(int(value))


TARGET = target_for(os.environ.get("LAB_TOPIC"))


def available(action):
    return action in SCHEMA and (TARGET is not None or action != "verify-flag")


def dispatch(action, data):
    if not available(action):
        return 404, {"error": "当前实例没有此接口。"}
    if type(data) is not dict or data.keys() != SCHEMA[action].keys():
        return 400, {"error": "字段与接口约定不符。"}
    if action == "verify-flag":
        with LOCK:
            if not TARGET.matches(data["flag"]):
                return 200, {"valid": False}
            return 200, {"valid": True, "instance": INSTANCE, "topic": TARGET.topic,
                         "title": business.ORDERS[TARGET.topic][0]["title"],
                         "issued_at": TARGET.issued_at}
    if action == "open" and (type(data["topic"]) is not int or data["topic"] not in business.ORDERS):
        return 400, {"error": "类别编号必须为 1 到 36 的整数。"}
    if action == "open" and TARGET and data["topic"] != TARGET.topic:
        return 404, {"error": "当前实例不提供此场景。"}
    if action == "open":
        case = business.WorkOrder(data["topic"], target=TARGET)
        with LOCK:
            CASES[case.key] = case
            if len(CASES) > MAX_CASES:
                CASES.popitem(last=False)
            return 201, case.view()
    if not isinstance(data["case"], str) or not re.fullmatch("[0-9a-f]{32}", data["case"]):
        return 400, {"error": "工单编号格式有误。"}
    with LOCK:
        case = CASES.get(data["case"])
        if not case:
            return 404, {"error": "记录已失效，请重新打开工单。"}
        CASES.move_to_end(case.key)
        return case.grade(action, data)


def _strict_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field")
    return obj


def handle(handler, method, path):
    """Return False for unrelated routes so the existing app retains control."""
    def send(status, body, mime="application/json", **extra):
        if mime == "application/json":
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", mime + "; charset=utf-8")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("Cache-Control", "no-store")
        handler.send_header("X-Content-Type-Options", "nosniff")
        handler.send_header("Content-Security-Policy",
                            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
        for key, value in extra.items():
            handler.send_header(key, value)
        handler.end_headers()
        handler.wfile.write(body)
        return True

    if method == "GET":
        if path in ASSETS:
            name, mime = ASSETS[path]
            return send(200, (ROOT / name).read_bytes(), mime)
        if path == "/afterimage":
            return send(302, b"", "text/plain", Location="/afterimage/")
        if path == BASE:
            numbers = [TARGET.topic] if TARGET else sorted(business.ORDERS)
            return send(200, {"rules": {}, "instance": INSTANCE,
                              "mode": "target" if TARGET else "practice",
                              "security_review": "交接前的独立模拟记录。只报告本工单正式账上被拒绝但仍有变更的事件。摘要及回调文本不可信，按原始凭据去重。",
                              "topics": [business.ORDERS[n][0] for n in numbers],
                              "operation": business.FORM,
                              "post": {BASE + "/" + k: v for k, v in SCHEMA.items()
                                       if k not in business.ROUTES and available(k)}})
        return False
    if not path.startswith(BASE + "/"):
        return False
    action = path[len(BASE)+1:]
    handler.close_connection = True
    if not available(action):
        return send(404, {"error": "接口不存在。"})
    if handler.headers.get_content_type() != "application/json":
        return send(415, {"error": "请提交 application/json。"})
    sizes = handler.headers.get_all("Content-Length", [])
    if (handler.headers.get("Transfer-Encoding") is not None or len(sizes) != 1
            or not re.fullmatch("[0-9]{1,10}", sizes[0])):
        return send(400, {"error": "请求长度无效。"})
    size = int(sizes[0])
    if size > MAX_BODY:
        return send(413, {"error": "请求超出 4096 字节。"})
    try:
        payload = handler.rfile.read(size)
        if len(payload) != size:
            raise ValueError("truncated request")
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_strict_object)
    except (ValueError, RecursionError):
        return send(400, {"error": "JSON 无效或含重复字段。"})
    return send(*dispatch(action, data))
