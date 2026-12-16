"""Afterimage / 折返站. Shared HTTP adapter for the range and local practice."""
import json
import os
import re
import secrets
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from . import business, engine, review

ROOT = Path(__file__).parent
BASE = "/api/afterimage"
ASSETS = {"/afterimage/": ("desk.html", "text/html"),
          "/afterimage/classic": ("index.html", "text/html"),
          "/afterimage/desk.js": ("desk.js", "text/javascript"),
          "/afterimage/desk.css": ("desk.css", "text/css"),
          "/afterimage/mark.svg": ("mark.svg", "image/svg+xml"),
          "/afterimage/ui.js": ("ui.js", "text/javascript"),
          "/afterimage/ui.css": ("ui.css", "text/css")}
RULES = {
    "archive": [
        "12 个对象按 ID 区分，同音不代表同一对象。v2 原始字段依次为 L、R，v1 则为 R、L。用袋中的 9 个 ID 各补一个空位，已知引用不消耗袋中条目。",
        "每条探针独立冷启动。读 L 或 R 前，看当前对象此前的离开次数。奇数次就交换方向，偶数次照读。沿引用移动，给出发对象记一次离开，自环也算。",
        "音轨从第一个落点开始，? 表示丢帧。去重数按对象 ID 计算，包含起点。恰有一整条探针来自旧快照，找出它并让其余八条完全成立。"
    ],
    "reel": [
        "三个队列各有六张卡，队内顺序固定。18 拍共用一个游标，开始时所有离开次数和槽位清零。每拍取一张队首卡，沿用第一关换向规则，先移动，再操作落点的槽。",
        "IN 写入外来标记，SYS 写入本地标记，均覆盖原值，标记取写入卡号。SIM 只预演，RUN 对非空槽落印并清空，CLR 仅清空。空槽上的后三种操作都无效果。",
        "音为落点音色，占为操作前该槽是否非空，存为操作后全局非空槽总数。缺帧不设约束。这次没有旧数据。还原完整顺序并指出唯一一次外来标记落印的写入卡、RUN 卡和槽 ID。"
    ],
}
SCHEMA = {
    "new": {}, "resume": {"case": "string"},
    "restore": {"case": "string", "links": {"<object ID>": "<missing target ID>"},
                "stale": "probe ID"},
    "verify": {"case": "string", "order": "18 lane letters, six each of X Y Z",
               "source": "IN card ID", "run": "RUN card ID", "slot": "object ID"},
}
SCHEMA.update(business.SCHEMA)
MAX_BODY = 4096
MAX_CASES = 128
INSTANCE = secrets.token_hex(8)
CASES = OrderedDict()
LOCK = threading.Lock()
BUILD = threading.BoundedSemaphore(2)


def target_for(value):
    if value is None:
        return None
    if not re.fullmatch(r"[1-9]|[12][0-9]|3[0-6]", value):
        raise ValueError("LAB_TOPIC must be a single integer from 1 to 36")
    return review.Target(int(value))


TARGET = target_for(os.environ.get("LAB_TOPIC"))
LEGACY = {"new", "restore", "verify"}


def available(action):
    if TARGET is None:
        return action in SCHEMA and action != "verify-flag"
    return action in SCHEMA and action not in LEGACY


@dataclass
class Case:
    key: str
    archive: engine.Archive
    reel: engine.Reel
    first: str = ""
    second: str = ""

    def view(self):
        state = dict(case=self.key, archive=self.archive.evidence(),
                     stage=3 if self.second else 2 if self.first else 1)
        if self.first:
            state.update(restore_flag=self.first, links=self.archive.repair(),
                         stale=f"P{self.archive.stale+1:02}", reel=self.reel.evidence())
        if self.second:
            state.update(verify_flag=self.second, order=self.reel.order, proof=self.reel.proof)
        return state

    def grade(self, action, data):
        if action in business.SCHEMA or action in business.ROUTES:
            return 409, {"error": "案卷类型不匹配。"}
        if action == "restore":
            if (data["links"] != self.archive.repair()
                    or data["stale"] != f"P{self.archive.stale+1:02}"):
                return 422, {"error": "修复结果与探针证据不符。请检查换向、起点和旧快照。"}
            if not self.first:
                self.first = "flag{fold_" + secrets.token_hex(12) + "}"
        elif action == "verify":
            if not self.first:
                return 409, {"error": "请先完成对象恢复。"}
            if (data["order"] != self.reel.order
                    or any(data[k] != v for k, v in self.reel.proof.items())):
                return 422, {"error": "时序或落印证据不符。预演与本地落印均不计入。"}
            if not self.second:
                self.second = "flag{relay_" + secrets.token_hex(12) + "}"
        return 200, self.view()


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
    if action in ("new", "open"):
        if not BUILD.acquire(blocking=False):
            return 503, {"error": "正在生成其他案卷，请稍后重试。"}
        try:
            case = (business.WorkOrder(data["topic"], target=TARGET) if action == "open"
                    else Case(secrets.token_hex(16), *engine.create()))
        except RuntimeError:
            return 503, {"error": "本次出题超出预算，请重新开卷。"}
        finally:
            BUILD.release()
        with LOCK:
            CASES[case.key] = case
            if len(CASES) > MAX_CASES:
                CASES.popitem(last=False)
            return 201, case.view()
    if not isinstance(data["case"], str) or not re.fullmatch("[0-9a-f]{32}", data["case"]):
        return 400, {"error": "案卷编号格式有误。"}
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
        if TARGET and path in ("/afterimage/classic", "/afterimage/ui.css", "/afterimage/ui.js"):
            return send(404, {"error": "页面不存在。"})
        if path in ASSETS:
            name, mime = ASSETS[path]
            return send(200, (ROOT / name).read_bytes(), mime)
        if path == "/afterimage":
            return send(302, b"", "text/plain", Location="/afterimage/")
        if path == BASE:
            numbers = [TARGET.topic] if TARGET else sorted(business.ORDERS)
            return send(200, {"rules": {} if TARGET else RULES, "instance": INSTANCE,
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
