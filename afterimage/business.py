"""Local training work orders. Each transaction runs on an isolated copy of its records."""

from copy import deepcopy
from datetime import datetime, timezone
from secrets import randbelow, token_hex
from types import SimpleNamespace

ORDERS = {}
ROUTES = set()
SCHEMA = {"open": {"topic": "integer 1..36"}, "close": {"case": "string", "revision": "integer"}}
FORM = {"case": "string", "revision": "integer", "role": "string", "values": "object"}


class Refused(Exception):
    """Business rejection. No update is committed."""


def check(valid, reason):
    if not valid:
        raise Refused(reason)


def ticket(num, area, title, customer, request, tag):
    def register(fn):
        if num in ORDERS:
            raise ValueError("duplicate ticket")
        ORDERS[num] = (
            dict(
                id=num,
                area=area,
                title=title,
                customer=customer,
                request=request,
                tag=tag,
                ref=f"WO-{2300 + num}",
            ),
            fn,
        )
        return fn

    return register


class Book:
    def __init__(self, records, n, action=None, data=None):
        self.records, self.n = records, n
        self.action, self.data = action, data
        self.actions = []
        self.accepted = None
        self.complete = False

    def doc(self, name, **fields):
        return self.records.setdefault(name, fields)

    def op(self, path, role, label, **fields):
        spec = {}
        for key, raw in fields.items():
            if isinstance(raw, int):
                spec[key] = dict(type="integer", min=1, max=raw)
            elif isinstance(raw, list):
                spec[key] = dict(type="multiple", options=raw)
            else:
                spec[key] = dict(type="select", options=raw.split("|"))
        entry = dict(path=path, role=role, label=label, fields=spec)
        self.actions.append(entry)
        if self.action != path:
            return None
        check(role == self.data["role"], "请切换到该业务对应的岗位。")
        values = self.data["values"]
        check(type(values) is dict and values.keys() == spec.keys(), "请按表单填写全部业务字段。")
        for key, desc in spec.items():
            value = values[key]
            if desc["type"] == "integer":
                valid = type(value) is int and 1 <= value <= desc["max"]
            elif desc["type"] == "multiple":
                valid = (
                    type(value) is list
                    and 0 < len(value) <= len(desc["options"])
                    and all(v in desc["options"] for v in value)
                    and len(set(value)) == len(value)
                )
            else:
                valid = value in desc["options"]
            check(valid, f"请检查「{key}」的取值。")
        self.accepted = entry
        return SimpleNamespace(**values)


class WorkOrder:
    def __init__(self, number, n=None):
        self.topic, self.handler = ORDERS[number]
        self.n = n if n is not None else randbelow(5) + 1
        self.key = token_hex(16)
        self.ref = self.topic["ref"] + "-" + self.key[:5].upper()
        self.log, self.flag = [], ""
        self.records = {}
        self.build()

    def build(self, action=None, data=None):
        book = Book(deepcopy(self.records), self.n, action, data)
        self.handler(book)
        if not self.records:
            self.records = book.records
        return book

    def view(self):
        book = self.build()
        result = dict(
            case=self.key,
            reference=self.ref,
            topic=self.topic,
            stage=2 if self.flag else 1,
            revision=len(self.log),
            status="已结案" if self.flag else "处理中" if self.log else "待办理",
            documents=book.records,
            activity=self.log[:],
            actions=[] if self.flag else sorted(book.actions, key=lambda a: a["path"]),
        )
        if self.flag:
            result["flag"] = self.flag
        return result

    def grade(self, action, data):
        if action == "resume":
            return 200, self.view()
        if action not in ROUTES and action != "close":
            return 409, {"error": "此工单不支持该操作。"}
        if type(data["revision"]) is not int or data["revision"] != len(self.log):
            return 409, {"error": "单据已更新，请刷新后重新核对。"}
        if action == "close":
            if self.flag:
                return 200, self.view()
            if not self.build().complete:
                return 422, {"error": "业务复核未通过。请核对委托范围、关联单据与实际入账结果。"}
            self.flag = f"flag{{ops_{self.topic['id']:02}_{token_hex(12)}}}"
            return 200, self.view()
        if self.flag or len(self.log) >= 100:
            return 409, {"error": "工单已关闭或超过操作上限。"}
        try:
            book = self.build(action, data)
            check(book.accepted is not None, "当前业务没有此操作。")
            check(book.records != self.records, "单据未发生变化，请勿重复办理。")
        except Refused as exc:
            return 422, {"error": str(exc)}
        changes = {
            name: {k: v for k, v in doc.items() if self.records[name].get(k) != v}
            for name, doc in book.records.items()
            if doc != self.records[name]
        }
        self.records = book.records
        self.log.append(
            dict(
                seq=len(self.log) + 1,
                role=book.accepted["role"],
                label=book.accepted["label"],
                values=data["values"],
                changes=changes,
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
        )
        return 200, self.view()


def configure():
    # Static imports only. HTTP paths can select declared operations, never Python objects.
    from . import access, commerce, partners, publishing  # noqa: F401

    if sorted(ORDERS) != list(range(1, 37)):
        raise RuntimeError("incomplete business catalog")
    for number in ORDERS:
        book = WorkOrder(number, 1).build()
        paths = {op["path"] for op in book.actions}
        if len(paths) != len(book.actions) or book.complete:
            raise RuntimeError(f"invalid order {number}")
        ROUTES.update(paths)
    SCHEMA.update({k: FORM for k in ROUTES})


configure()
