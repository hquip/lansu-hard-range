"""Exercise all fictional operations without opening any external connections."""

import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import afterimage as app
from afterimage import business
from afterimage.__main__ import Handler


def journeys(n):
    # Values are bound to the form field names returned with this order.
    return {
        1: [("seal/revoke",), ("seal/delegate", "温禾", 1), ("contract/sign",), ("contract/deliver",)],
        2: [
            ("coupons/release", "834"),
            ("coupons/distribute", "江北", 25),
            ("coupons/distribute", "湖滨", 29 + n),
            ("coupons/settle",),
        ],
        3: [
            ("sales/aggregate", "一楼自营", "净销售额", ["品类", "净销售额"]),
            ("finance/attest", 12010 + 500 * n),
            ("sales/deliver",),
        ],
        4: [
            ("carrier/pause",),
            ("carrier/route", "华南"),
            ("carrier/sample", "业务积压"),
            ("carrier/resume",),
        ],
        5: [("files/unshare",), ("files/match", "B册", 820), ("files/send", "会员本人")],
        6: [("staff/seat", "许卿", "无"), ("crm/transfer", "常月", 5 + n), ("staff/seat", "常月", "跟进")],
        7: [
            ("warehouse/receive", "可售库存", 3 + n),
            ("warehouse/reclassify", "隔离库存", 1),
            ("returns/inspect",),
            ("payments/refund", "礼卡", 150),
            ("payments/refund", "银行卡", 169 * (3 + n) - 180),
        ],
        8: [
            ("catalog/map", "本厂合同", ["去重", "排除过期"]),
            ("catalog/convert", 30),
            ("catalog/preview",),
            ("catalog/commit",),
        ],
        9: [
            ("dealer/columns", ["型号", "批发价", "可售库存"]),
            ("dealer/retire",),
            ("dealer/products", "华中", ["茶壶", "茶杯"]),
            ("dealer/release", 83 + n),
        ],
        10: [
            ("screen/stop",),
            ("screen/program", "匿名叫号台", ["叫号", "影厅"]),
            ("screen/preview", 810 + n),
            ("screen/broadcast",),
        ],
        11: [
            ("dispatch/freeze",),
            ("recovery/clone", "夜间乙", "订单"),
            ("recovery/merge", "按订单号去重", "剔除"),
            ("recovery/reserve", 2 * (101 + n)),
            ("recovery/cutover",),
        ],
        12: [
            ("print/pause",),
            ("print/cancel", "丙"),
            ("print/cancel", "乙"),
            ("print/reissue", "三机", 24 + n),
            ("print/collect",),
            ("print/resume",),
        ],
        13: [
            ("invoice/attach", "附件丙"),
            ("invoice/check",),
            ("invoice/review",),
            ("expense/post", "印刷", 2000 + 50 * n),
        ],
        14: [
            ("labels/layout", "横版核准", 170),
            ("labels/proof",),
            ("labels/approve",),
            ("labels/print", 47 + n),
        ],
        15: [("badge/void",), ("badge/reissue", "西馆", 1 + n), ("gate/sync",), ("gate/admit",)],
        16: [
            ("partner/unlink",),
            ("partner/consent", "小川餐饮二部", ["接单", "配送"]),
            ("partner/activate",),
            ("delivery/assign",),
        ],
        17: [
            ("shift/grant", "季平", 3000 + 100 * n),
            ("shift/approve", "鲜食"),
            ("shift/escalate", "乳品"),
            ("shift/approve", "茶饮"),
            ("shift/revoke",),
        ],
        18: [
            ("devices/offline", "旧平板"),
            ("devices/offline", "工作手机"),
            ("staff/renew",),
            ("devices/enrol", 8 + n),
            ("service/restore",),
        ],
        19: [
            ("weekly/subscription", "暂停"),
            ("weekly/config", 30 + n, ["实销量", "书号"]),
            ("weekly/rebuild",),
            ("weekly/resend", 341 + n),
            ("weekly/subscription", "运行"),
        ],
        20: [
            ("outlet/select", ["月白", "海蓝"]),
            ("outlet/stock", 38 + n),
            ("outlet/fields", ["商品名", "颜色", "售价"]),
            ("outlet/publish",),
        ],
        21: [("org/move", "原零售部", 9 + n), ("org/sync", "仅主岗"), ("org/retire",)],
        22: [
            ("parcel/intercept",),
            ("shipping/change", "松涛路 9 号"),
            ("shipping/relabel", "店铺"),
            ("parcel/dispatch",),
        ],
        23: [
            ("reviews/hide", "评价乙"),
            ("reviews/redact", ["电话", "取件码"]),
            ("reviews/republish",),
            ("reviews/reindex",),
        ],
        24: [
            ("home/disable",),
            ("home/draft", 29 + n, "保留"),
            ("home/preview", "手机"),
            ("home/preview", "平板"),
            ("home/publish",),
        ],
        25: [("feed/remove",), ("feed/subscribe", "西线", ["延误", "订单"]), ("feed/backfill", 264, 270 + n)],
        26: [
            ("inbound/scan", "南包", 8 + n),
            ("inbound/scan", "北包", 10),
            ("freight/claim", 178),
            ("freight/confirm",),
        ],
        27: [
            ("campaign/end", "西店"),
            ("pricing/sync", "西店自提屏"),
            ("pos/quote",),
            ("pricing/sync", "西店网页"),
            ("pos/quote",),
        ],
        28: [
            ("postage/source", "总部继承"),
            ("postage/apply",),
            ("postage/test", 68 + 5 * n),
            ("postage/test", 69 + 5 * n),
        ],
        29: [
            ("manual/bind", ["德文安全页", "欧盟保修页", "通用装配图"], 6 + n),
            ("manual/recall",),
            ("manual/review",),
            ("packing/insert", 31 + n),
        ],
        30: [
            ("promo/bind", "广场店", 550 + n),
            ("promo/link", "直达新店"),
            ("promo/test", "会员端"),
            ("promo/test", "门店端"),
            ("promo/release",),
        ],
        31: [
            ("pos/shadow",),
            ("pos/catchup", 597, 610 + n),
            ("pos/reconcile", 14 + n),
            ("pos/switch",),
            ("pos/retire",),
        ],
        32: [
            ("stock/dispose", "合格入库", 76 - n),
            ("stock/dispose", "退供", 4 + n),
            ("vendor/credit", 35 * (4 + n)),
            ("payables/book", 2400 - 35 * (4 + n)),
        ],
        33: [
            ("repair/extract", ["故障码", "设备型号"]),
            ("repair/review",),
            ("repair/dispatch", "蓝杉设备"),
            ("repair/ack", 410 + n),
        ],
        34: [("cold/expire",), ("cold/lend", "二仓至一仓", 8 + n), ("cold/hold", 21 + n), ("cold/unload",)],
        35: [
            ("purchase/request", 6800 + 1800 * n),
            ("purchase/authorize", "周平" if n == 1 else "郑岚"),
            ("purchase/pay",),
            ("purchase/retain", 1200 + 200 * n),
        ],
        36: [
            ("franchise/share", ["未履约订单", "售后联系人"]),
            ("franchise/import", 12 + n, 9 + n),
            ("franchise/reconcile",),
            ("franchise/end",),
        ],
    }


def payload(view, move):
    path, *args = move
    op = next(o for o in view["actions"] if o["path"] == path)
    return dict(
        case=view["case"],
        revision=view["revision"],
        role=op["role"],
        values=dict(zip(op["fields"], args, strict=True)),
    )


def transact(book, move):
    return book.grade(move[0], payload(book.view(), move))


class Workflows(unittest.TestCase):
    def test_all_variations(self):
        self.assertEqual(len(business.ORDERS), 36)
        seen = set()
        for n in range(1, 6):
            for topic, moves in journeys(n).items():
                with self.subTest(topic=topic, n=n):
                    case = business.WorkOrder(topic, n)
                    view = case.view()
                    for move in moves:
                        self.assertNotIn("flag", view)
                        self.assertEqual(case.grade("close", {"revision": view["revision"]})[0], 422)
                        old = view["revision"]
                        status, view = transact(case, move)
                        self.assertEqual(status, 200, (move, view.get("error")))
                        seen.add(move[0])
                        self.assertEqual(view["revision"], old + 1)
                        self.assertTrue(view["activity"][-1]["changes"])
                    complete = {"revision": len(moves)}
                    status, result = case.grade("close", complete)
                    self.assertEqual(status, 200)
                    self.assertEqual(result["status"], "已结案")
                    self.assertNotIn("flag",result)
                    self.assertNotIn("flag",result["security"])
                    self.assertEqual(case.grade("close", complete), (200, result))
                    self.assertFalse(result["actions"])
                    self.assertEqual(case.grade(moves[0][0], complete)[0], 409)
        self.assertEqual(seen, business.ROUTES)

    def test_repeated_refund_and_partial_transactions(self):
        case = business.WorkOrder(7, 2)
        for move in journeys(2)[7][:3]:
            self.assertEqual(transact(case, move)[0], 200)
        self.assertEqual(transact(case, ("payments/refund", "银行卡", 30))[0], 422)
        self.assertEqual(transact(case, ("payments/refund", "礼卡", 100))[0], 200)
        before = case.view()
        self.assertEqual(transact(case, ("payments/refund", "礼卡", 100))[0], 422)
        self.assertEqual(before, case.view())
        self.assertEqual(transact(case, ("payments/refund", "礼卡", 50))[0], 200)
        self.assertEqual(transact(case, journeys(2)[7][-1])[0], 200)
        self.assertTrue(case.build().complete)

    def test_changed_invoice_and_template_invalidate_review(self):
        for topic, change, publish in [
            (13, ("invoice/attach", "附件丁"), ("expense/post", "印刷", 2050)),
            (24, ("home/draft", 30, "隐藏"), ("home/publish",)),
        ]:
            case = business.WorkOrder(topic, 1)
            for move in journeys(1)[topic][:-1]:
                self.assertEqual(transact(case, move)[0], 200)
            self.assertEqual(transact(case, change)[0], 200)
            self.assertEqual(transact(case, publish)[0], 422)
            self.assertFalse(case.build().complete)

    def test_validation(self):
        case = business.WorkOrder(7, 3)
        view = case.view()
        path = "warehouse/receive"
        good = payload(view, (path, "隔离库存", 1))
        for bad in (
            dict(good, role="财务"),
            dict(good, values={}),
            dict(good, values=[]),
            dict(good, values=dict(去向="可售库存", 件数=True)),
            dict(good, values=dict(去向="可售库存", 件数=-1)),
        ):
            self.assertEqual(case.grade(path, bad)[0], 422)
        self.assertEqual(case.grade("staff/seat", good)[0], 422)
        self.assertEqual(case.view(), view)

    def test_same_revision_is_processed_once(self):
        _, first = app.dispatch("open", dict(topic=7))
        path = "warehouse/receive"
        args = payload(first, (path, "可售库存", 1))
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: app.dispatch(path, args)[0], range(8)))
        self.assertEqual(sorted(results), [200] + [409] * 7)
        self.assertEqual(app.dispatch("resume", {"case": first["case"]})[1]["revision"], 1)


class Quiet(Handler):
    def log_message(self, *a):
        pass


class BusinessHTTP(unittest.TestCase):
    def test_all_over_http(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Quiet) as srv:
            worker = threading.Thread(target=srv.serve_forever, daemon=True)
            worker.start()

            def post(path, fields, expect=200):
                c = HTTPConnection(*srv.server_address, timeout=5)
                try:
                    c.request(
                        "POST",
                        app.BASE + "/" + path,
                        json.dumps(fields),
                        {"Content-Type": "application/json"},
                    )
                    res = c.getresponse()
                    out = json.loads(res.read())
                    self.assertEqual(res.status, expect, (path, out.get("error")))
                    return out
                finally:
                    c.close()

            try:
                for invalid in (0, True, 37, [], {}):
                    post("open", dict(topic=invalid), 400)
                for old in ("clock", "trace", "audit"):
                    post(old, {}, 404)
                for topic in business.ORDERS:
                    view = post("open", dict(topic=topic), 201)
                    key = view["case"]
                    self.assertNotIn("clock", view)
                    self.assertNotIn("flag", view)
                    for move in journeys(app.CASES[key].n)[topic]:
                        view = post(move[0], payload(view, move))
                    result = post("close", dict(case=key, revision=view["revision"]))
                    self.assertNotIn("flag", result)
                    self.assertNotIn("flag", result["security"])
                    self.assertEqual(result, post("resume", dict(case=key)))
            finally:
                srv.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
