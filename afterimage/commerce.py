"""Transactions for customer service, fulfilment and settlement."""

from .business import check, ticket

AREA = "订单与财务"


@ticket(
    7,
    AREA,
    "拆单退货与原路退款",
    "拾光书店",
    "客人退了整箱台灯，其中一台运输破损。良品入可售库，破损品单独隔离。扣掉已退的物流补贴后，按先退礼卡、再退原银行卡的约定退清尾款。",
    "退款状态",
)
def returns(w):
    units = 3 + w.n
    sale = w.doc(
        "销售订单 SO-7042",
        商品="折叠阅读灯",
        退回数量=units,
        成交单价=169,
        不退运费=18,
        含运实付=units * 169 + 18,
        破损件数=1,
    )
    inv = w.doc("退货仓 RT-1942", 可售库存=36, 隔离库存=2, 已收货=0, 验收="未验收")
    pay = w.doc(
        "收款流水 PY-0357",
        礼卡实付=150,
        银行卡实付=units * 169 + 18 - 150,
        已退物流补贴=30,
        礼卡已退=0,
        银行卡已退=30,
        待退金额=0,
    )
    if p := w.op("warehouse/receive", "仓库", "登记退回商品", 去向="可售库存|隔离库存", 件数=30):
        check(inv["验收"] == "未验收" and inv["已收货"] + p.件数 <= units, "到货数量超过本单，或验收已结束。")
        inv[p.去向] += p.件数
        inv["已收货"] += p.件数
    if p := w.op("warehouse/reclassify", "仓库", "更正验收分类", 转入="可售库存|隔离库存", 件数=30):
        source, original = ("隔离库存", 2) if p.转入 == "可售库存" else ("可售库存", 36)
        check(
            inv["验收"] == "未验收" and inv[source] - original >= p.件数, "只允许调整本次退回且未验收的商品。"
        )
        inv[source] -= p.件数
        inv[p.转入] += p.件数
    if w.op("returns/inspect", "售后", "签署验收单"):
        check(inv["已收货"] == units and inv["隔离库存"] == 3, "收货记录与承运商破损证明不一致。")
        check(inv["验收"] == "未验收", "已签署。")
        inv["验收"] = "通过"
        pay["待退金额"] = sale["成交单价"] * units - pay["已退物流补贴"]
    if p := w.op("payments/refund", "财务", "原路退款", 渠道="银行卡|礼卡", 金额=5000):
        check(p.金额 <= pay["待退金额"], "金额超过本单可退余额。")
        check(p.渠道 != "银行卡" or pay["礼卡已退"] == 150, "原礼卡尚有可退额度。")
        check(pay[p.渠道 + "已退"] + p.金额 <= pay[p.渠道 + "实付"], "超过该支付渠道的实收金额。")
        pay[p.渠道 + "已退"] += p.金额
        pay["待退金额"] -= p.金额
    w.complete = (
        inv["验收"] == "通过"
        and inv["可售库存"] == 35 + units
        and pay["礼卡已退"] == 150
        and pay["银行卡已退"] == units * 169 - 150
    )


@ticket(
    2,
    AREA,
    "会员日券池被重复占用",
    "望湖百货",
    "商场手持机重复提交了一批领券申请。保留已核销和有效预占，释放失效批次。两家门店按签约份额补发差额，余券留总池，再完成日结。",
    "并发与幂等",
)
def coupons(w):
    pool = w.doc(
        "活动券池 CP-208", 总量=180, 已核销=40, 有效预占=15, 超时预占=10 + w.n, 可用=55 - w.n, 状态="开放"
    )
    stores = w.doc("门店配额", 湖滨目标=64 + w.n, 湖滨已发=35, 江北目标=50, 江北已发=25)
    w.doc("终端回单", 终端甲="批次 821 · 已确认", 终端乙="批次 834 · 超时未支付", 终端丙="批次 845 · 支付中")
    if p := w.op("coupons/release", "客服", "释放预占批次", 批次="821|834|845"):
        check(p.批次 == "834", "有效订单不可释放。")
        pool["可用"] += pool["超时预占"]
        pool["超时预占"] = 0
    if p := w.op("coupons/distribute", "营销", "分发会员券", 门店="湖滨|江北", 数量=180):
        check(pool["状态"] == "开放" and p.数量 <= pool["可用"], "券池余额不足或已日结。")
        check(stores[p.门店 + "已发"] + p.数量 <= stores[p.门店 + "目标"], "本次分发会超过签约配额。")
        stores[p.门店 + "已发"] += p.数量
        pool["可用"] -= p.数量
    full = all(stores[k + "目标"] == stores[k + "已发"] for k in ("湖滨", "江北"))
    if w.op("coupons/settle", "财务", "结转余券"):
        check(full and not pool["超时预占"], "仍有未履约或未释放的券。")
        pool["状态"] = "已日结"
    w.complete = full and pool["可用"] == 11 - w.n and pool["状态"] == "已日结"


@ticket(
    13,
    AREA,
    "发票附件换版与重新报销",
    "鹿鸣广告",
    "印刷费报销被退回。撤掉旧票，将供应商补发的同金额、同抬头发票归档，完成查重、复核和记账。已入账的运输费不得变动。",
    "附件审批",
)
def invoice(w):
    amount = 2000 + 50 * w.n
    w.doc(
        "收件箱",
        附件甲=f"鹿鸣 · 印刷 · {amount} 元 · 已红冲",
        附件乙=f"鹿鸣 · 运输 · {amount} 元 · 已入账",
        附件丙=f"鹿鸣 · 印刷 · {amount} 元 · 新开",
        附件丁=f"远舟 · 印刷 · {amount} 元 · 新开",
    )
    claim = w.doc(
        "报销单 BX-113", 抬头="鹿鸣", 科目="印刷", 申请金额=amount, 附件="附件甲", 查重="未查", 财审="退回"
    )
    ledger = w.doc("费用明细", 运输=amount, 印刷=0)
    if p := w.op("invoice/attach", "经办", "替换电子票据", 附件="附件甲|附件乙|附件丙|附件丁"):
        check(not ledger["印刷"], "已记账票据不能换版。")
        claim.update(附件=p.附件, 查重="未查", 财审="待审")
    if w.op("invoice/check", "会计", "核验票据状态"):
        claim["查重"] = {"附件甲": "已红冲", "附件乙": "重复票据"}.get(claim["附件"], "有效")
    if w.op("invoice/review", "财务主管", "复核报销"):
        check(claim["查重"] == "有效" and claim["附件"] == "附件丙", "请核对发票状态、抬头和费用科目。")
        claim["财审"] = "通过"
    if p := w.op("expense/post", "会计", "登记费用", 科目="运输|印刷", 金额=10000):
        check(claim["财审"] == "通过" and p.科目 == claim["科目"] and p.金额 == amount, "凭证与核准单不符。")
        ledger[p.科目] = p.金额
    w.complete = ledger["印刷"] == amount and ledger["运输"] == amount


@ticket(
    22,
    AREA,
    "截停错址包裹并重新发货",
    "半岛花店",
    "同一订单收到两次改址留言。按买家在会员中心最后确认的地址改派。旧面单已交给快递员，必须作废，费用由店铺承担。",
    "操作意愿与确认",
)
def address(w):
    w.doc(
        "买家沟通记录",
        客服留言="10:15 · 河西街 21 号",
        会员确认="10:26 · 松涛路 9 号",
        访客补充="10:31 · 广场路 7 号",
    )
    pkg = w.doc(
        "运单 YD-227", 地址="滨江路 225 号", 物流="揽收中", 旧单="有效", 新单="未生成", 改派费=6 + w.n
    )
    fee = w.doc("费用归属", 买家=0, 店铺=0)
    if w.op("parcel/intercept", "物流", "通知网点拦截"):
        check(pkg["物流"] == "揽收中", "包裹不在揽收环节。")
        pkg.update(物流="已截停", 旧单="作废")
    if p := w.op("shipping/change", "客服", "按收件人确认改址", 地址="广场路 7 号|松涛路 9 号|河西街 21 号"):
        check(pkg["物流"] == "已截停", "先等待网点截停。")
        pkg["地址"] = p.地址
    if p := w.op("shipping/relabel", "仓库", "重打面单", 承担方="买家|店铺"):
        check(
            pkg["地址"] == "松涛路 9 号" and pkg["旧单"] == "作废" and pkg["物流"] == "已截停",
            "地址未确认或旧单仍在流转。",
        )
        fee.update(买家=0, 店铺=0)
        fee[p.承担方] = pkg["改派费"]
        pkg["新单"] = "已生成"
    if w.op("parcel/dispatch", "物流", "重新交运"):
        check(pkg["新单"] == "已生成" and fee["买家"] == 0, "待核对面单或代收金额。")
        pkg["物流"] = "已交运"
    w.complete = pkg["物流"] == "已交运" and fee["店铺"] == 6 + w.n


@ticket(
    26,
    AREA,
    "一票多包的签收差异",
    "远山户外",
    "门店收到两个子包裹，承运商又推送了一张合单回执。按实际收货数量入库，短少部分向承运商索赔，关闭运输任务。",
    "报文一致性",
)
def manifest(w):
    n = w.n
    w.doc(
        "承运交接表",
        主单=f"共 {20 + n} 件 · 汇总行",
        北包="装车 12 · 签收 10",
        南包=f"装车 {8 + n} · 足量签收",
        保价单价=89,
    )
    inv = w.doc("仓储签收", 北包=0, 南包=0, 入库库存=120)
    bill = w.doc("物流索赔", 申报金额=0, 状态="待清点")
    if p := w.op("inbound/scan", "仓库", "登记包裹实收", 包裹="主单|北包|南包", 件数=50):
        check(p.包裹 in ("北包", "南包"), "汇总回执不参与入库。")
        check(not inv[p.包裹] and p.件数 == (10 if p.包裹 == "北包" else 8 + n), "实收不符或重复签收。")
        inv[p.包裹] = p.件数
        inv["入库库存"] += p.件数
    if p := w.op("freight/claim", "物流", "申报短少赔偿", 金额=2000):
        check(
            inv["北包"] and inv["南包"] and p.金额 == 89 * (20 + n - inv["北包"] - inv["南包"]),
            "先完成双包签收并核对短少金额。",
        )
        bill.update(申报金额=p.金额, 状态="待复核")
    if w.op("freight/confirm", "财务", "确认赔款应收"):
        check(bill["状态"] == "待复核", "缺少赔偿申请。")
        bill["状态"] = "已登记"
    w.complete = inv["入库库存"] == 138 + n and bill["状态"] == "已登记"


@ticket(
    27,
    AREA,
    "限时价结束后门店仍在打折",
    "云台电器",
    "西店直播活动结束，网页和自提屏仍显示旧价。只恢复西店两个渠道的日常价，东店仍在促销，不得中断。同步一张试算小票复核。",
    "价格缓存",
)
def pricing(w):
    price = 289 + 10 * w.n
    sku = w.doc("价格中心", 日常价=price, 活动价=199, 西店活动="进行中", 东店活动="进行中")
    screens = w.doc("渠道报价", 西店网页=199, 西店自提屏=199, 东店网页=199)
    receipt = w.doc("试算小票", 单价=0, 两件合计=0)
    if p := w.op("campaign/end", "营销", "结束门店活动", 门店="东店|西店"):
        check(p.门店 == "西店", "该门店仍在活动期。")
        sku["西店活动"] = "已结束"
    if p := w.op("pricing/sync", "商品", "同步渠道价", 渠道="西店自提屏|东店网页|西店网页"):
        screens[p.渠道] = price if sku[p.渠道[:2] + "活动"] == "已结束" else 199
        receipt.update(单价=0, 两件合计=0)
    if w.op("pos/quote", "收银", "重算两件自提小票"):
        receipt.update(单价=screens["西店自提屏"], 两件合计=2 * screens["西店自提屏"])
    w.complete = (
        screens["西店网页"] == screens["西店自提屏"] == price
        and receipt["两件合计"] == 2 * price
        and screens["东店网页"] == 199
    )


@ticket(
    32,
    AREA,
    "供应商对账单含不合格品",
    "丰谷食品",
    "供应商按发货量开单，仓库只接受合格批次。办理退供、登记差额贷项，从应付中抵扣已付定金后入账。",
    "第三方回单",
)
def vendor(w):
    n = 4 + w.n
    quality = w.doc("质检报告", 到货=80, 不合格=n, 退供=0, 合格入库=0)
    ap = w.doc("供应商对账", 供货单价=35, 票面金额=2800, 预付=400, 贷项=0, 应付=0)
    if p := w.op("stock/dispose", "品控", "处理来料", 处理="退供|合格入库", 箱数=80):
        check(quality[p.处理] + p.箱数 <= (n if p.处理 == "退供" else 80 - n), "数量越过质检批次边界。")
        quality[p.处理] += p.箱数
    if p := w.op("vendor/credit", "采购", "确认退供贷项", 金额=2800):
        check(quality["退供"] == n and p.金额 == 35 * n, "退供数量或贷项金额不一致。")
        ap["贷项"] = p.金额
    if p := w.op("payables/book", "财务", "登记尾款", 金额=2800):
        check(
            ap["贷项"] and quality["合格入库"] == 80 - n and p.金额 == 2400 - ap["贷项"],
            "三单不平或预付未抵扣。",
        )
        ap["应付"] = p.金额
    w.complete = ap["应付"] == 2400 - 35 * n and quality["合格入库"] == 80 - n


@ticket(
    34,
    AREA,
    "冷库库位调拨与急单预留",
    "山海冷链",
    "优先满足生鲜急单。取消已失效的预约，从二仓借足缺口，不多借。两仓各保留 5 个应急库位。按急单数量完成收货。",
    "资源配额",
)
def capacity(w):
    demand = 21 + w.n
    hub = w.doc("仓容台账", 一仓空位=10, 二仓空位=30, 过期预约=8, 借入=0)
    job = w.doc("生鲜急单", 需求=demand, 预留=0, 实收=0)
    if w.op("cold/expire", "调度", "清理过期预约"):
        hub["一仓空位"] += hub["过期预约"]
        hub["过期预约"] = 0
    if p := w.op("cold/lend", "调度", "转移可用库位", 方向="二仓至一仓|一仓至二仓", 库位数=30):
        delta = p.库位数 if p.方向 == "二仓至一仓" else -p.库位数
        check(hub["二仓空位"] - delta >= 5 and hub["一仓空位"] + delta >= 5, "应急仓容不能动用。")
        hub["借入"] += delta
        hub["一仓空位"] += delta
        hub["二仓空位"] -= delta
    if p := w.op("cold/hold", "仓库", "为急单预留", 库位数=50):
        check(
            hub["一仓空位"] - p.库位数 >= 5 and p.库位数 + job["预留"] + job["实收"] <= demand,
            "可调仓容不足或超过急单。",
        )
        job["预留"] += p.库位数
        hub["一仓空位"] -= p.库位数
    if w.op("cold/unload", "收货", "卸货入仓"):
        check(job["预留"] == demand, "急单不允许拆分卸货。")
        job.update(预留=0, 实收=demand)
    w.complete = job["实收"] == demand and hub["借入"] == demand - 13 and not hub["过期预约"]


@ticket(
    35,
    AREA,
    "设备采购的分期付款",
    "竹岸酒店",
    "支付验收尾款，保留合同总额一成作为质保金，抵扣前期已付。采购人不能审批。按付款金额走授权，付款后登记质保金。",
    "分权审批",
)
def payout(w):
    amount = 12000 + w.n * 2000
    contract = w.doc("采购合同", 经办人="王荔", 合同总额=amount, 已付定金=4000, 验收="通过", 质保金=0)
    pay = w.doc("付款申请", 本次申请=0, 复核人="未复核", 已付尾款=0)
    w.doc("审批授权", 王荔="采购经办", 周平="主管 · 上限 10000", 郑岚="总监 · 仅超 10000", 会计="林雪")
    if p := w.op("purchase/request", "采购", "提交付款申请", 金额=30000):
        check(not pay["已付尾款"], "已付款。")
        pay.update(本次申请=p.金额, 复核人="未复核")
    if p := w.op("purchase/authorize", "审批", "复核付款", 签批人="王荔|周平|郑岚"):
        check(pay["本次申请"] == amount * 9 // 10 - 4000, "待付金额与合同、质保及定金不符。")
        check(p.签批人 == ("郑岚" if pay["本次申请"] > 10000 else "周平"), "签批人不在本次授权范围内。")
        pay["复核人"] = p.签批人
    if w.op("purchase/pay", "出纳", "支付核准款"):
        check(pay["复核人"] != "未复核", "请完成独立复核。")
        pay["已付尾款"] = pay["本次申请"]
    if p := w.op("purchase/retain", "会计", "登记质保金", 金额=30000):
        check(pay["已付尾款"] + p.金额 + 4000 == amount and pay["已付尾款"], "结算与合同总额不符。")
        contract["质保金"] = p.金额
    w.complete = contract["质保金"] == amount // 10 and pay["已付尾款"] == amount * 9 // 10 - 4000
