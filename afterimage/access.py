"""Fictional staff, membership, device and franchise records."""

from .business import check, ticket

AREA = "门店与人员"


@ticket(
    1,
    AREA,
    "合同换版后重办用印",
    "森野设计",
    "客户更换了合同附件。作废旧委托，按公章台账给本项目在岗商务一次签章资格。完成用印，寄送客户留档，不能留下长期委托。",
    "签章委托",
)
def seal(w):
    rev = w.n + 2
    doc = w.doc("合同 HT-008", 生效版本=rev, 已签版本=rev - 1, 归档="未寄送")
    auth = w.doc("用印委托", 被委托人="李琪", 绑定版本=rev - 1, 剩余次数=3)
    w.doc("项目花名册", 李琪="已调离", 温禾="本项目商务", 付杨="外部审计")
    if w.op("seal/revoke", "法务", "撤销未用委托"):
        auth.update(被委托人="无", 剩余次数=0)
    if p := w.op("seal/delegate", "法务", "签发新版委托", 姓名="温禾|付杨|李琪", 可用次数=5):
        check(not auth["剩余次数"] and doc["归档"] == "未寄送", "仍有有效委托或已归档。")
        auth.update(被委托人=p.姓名, 剩余次数=p.可用次数, 绑定版本=rev)
    if w.op("contract/sign", "商务", "签署当前合同"):
        check(
            auth["绑定版本"] == rev and auth["被委托人"] == "温禾" and auth["剩余次数"] == 1,
            "需要本项目商务持单次委托。",
        )
        doc["已签版本"] = rev
        auth["剩余次数"] = 0
    if w.op("contract/deliver", "档案", "交付签章副本"):
        check(doc["已签版本"] == rev, "签章版本与附件不一致。")
        doc["归档"] = "客户已收"
    w.complete = doc["归档"] == "客户已收" and auth["剩余次数"] == 0


@ticket(
    6,
    AREA,
    "离职客户经理的在途商机",
    "清禾茶社",
    "调离人员名下只有进行中的商机交给同店接任者。已结案档案保留原属，撤回旧协作席位，新人只负责跟进，不得改价。",
    "对象与字段授权",
)
def handoff(w):
    staff = w.doc("店员档案", 许卿="南门店 · 离职", 常月="南门店 · 接任", 柳枫="北门店 · 同名客户经理")
    leads = w.doc(
        "客户跟进", 在谈客户=5 + w.n, 已结案=17, 当前负责人="许卿", 档案负责人="许卿", 待交接=5 + w.n
    )
    account = w.doc("协作席位", 许卿="跟进与改价", 常月="无", 柳枫="无")
    if p := w.op("crm/transfer", "店长", "转交在谈客户", 接任人="柳枫|常月", 客户数=30):
        check("南门店" in staff[p.接任人] and p.客户数 <= leads["待交接"], "不能跨店交接或重复移交。")
        leads["待交接"] -= p.客户数
        if not leads["待交接"]:
            leads["当前负责人"] = p.接任人
    if p := w.op("staff/seat", "人事", "调整协作席位", 店员="许卿|常月|柳枫", 工作范围="无|跟进|跟进与改价"):
        check(p.店员 != "柳枫" and (p.工作范围 == "无" or p.店员 == "常月"), "非本店在岗员工不能开通。")
        account[p.店员] = p.工作范围
    w.complete = (
        leads["当前负责人"] == "常月"
        and leads["档案负责人"] == "许卿"
        and account["常月"] == "跟进"
        and account["许卿"] == "无"
    )


@ticket(
    15,
    AREA,
    "展会换场补发工作证",
    "桥湾会展",
    "持证人从主馆转到西馆，按排班补发当日证，旧证失效。西馆设备需收到最新名册，登记实际入场，保留原馆历史工时。",
    "JWT 与票证",
)
def passbook(w):
    staff = w.doc("排班", 员工="乐宁", 新场馆="西馆", 允许班次=1 + w.n, 已计工时=6)
    badge = w.doc("通行证", 旧证="在用", 场馆="主馆", 班次=1, 版次=8)
    gate = w.doc("西馆闸机", 名册版次=8, 本日入场=0)
    if w.op("badge/void", "票务", "挂失原证"):
        badge["旧证"] = "停用"
    if p := w.op("badge/reissue", "票务", "补发当日证", 场馆="西馆|主馆|东馆", 班次=8):
        check(badge["旧证"] == "停用" and not gate["本日入场"], "旧证仍有效或已经入场。")
        badge.update(场馆=p.场馆, 班次=p.班次, 版次=badge["版次"] + 1)
    if w.op("gate/sync", "场务", "下发西馆名册"):
        gate["名册版次"] = badge["版次"]
    if w.op("gate/admit", "检票", "为乐宁办理入场"):
        check(
            badge["场馆"] == "西馆"
            and badge["班次"] == staff["允许班次"]
            and gate["名册版次"] == badge["版次"],
            "排班、票面与设备名册不一致。",
        )
        gate["本日入场"] = 1
    w.complete = gate["本日入场"] == 1 and staff["已计工时"] == 6


@ticket(
    16,
    AREA,
    "外卖平台更换签约商户",
    "小川食堂",
    "南店换了营业主体。解除旧授权，按新合同只开接单与配送，保留北店。将积压订单投到新商户名下。",
    "OAuth 与单点登录",
)
def partner(w):
    terms = w.doc("签约方", 南店="小川餐饮二部", 北店="小川餐饮一部", 禁止共享="会员资料")
    link = w.doc("商户连接", 授权主体="小川餐饮一部", 服务=["接单", "会员资料"], 状态="旧约", 北店="正常")
    jobs = w.doc("待接外卖", 待分发=10 + w.n, 二部已接=0)
    if w.op("partner/unlink", "商户管理员", "解除南店旧约"):
        check(link["状态"] == "旧约", "未找到旧合同。")
        link.update(授权主体="无", 服务=[], 状态="未绑定")
    if p := w.op(
        "partner/consent",
        "店长",
        "确认新服务协议",
        主体="小川餐饮一部|小川餐饮二部",
        范围=["配送", "会员资料", "接单"],
    ):
        check(link["状态"] in ("未绑定", "待生效"), "需解除旧委托。")
        link.update(授权主体=p.主体, 服务=p.范围, 状态="待生效")
    if w.op("partner/activate", "商户管理员", "复核主体并生效"):
        check(
            link["授权主体"] == terms["南店"] and set(link["服务"]) == {"接单", "配送"},
            "主体或范围不符合南店协议。",
        )
        link["状态"] = "新约生效"
    if w.op("delivery/assign", "配送", "分发积压订单"):
        check(link["状态"] == "新约生效", "南店连接尚未恢复。")
        jobs["二部已接"] += jobs["待分发"]
        jobs["待分发"] = 0
    w.complete = jobs["二部已接"] == 10 + w.n and link["北店"] == "正常"


@ticket(
    17,
    AREA,
    "店长请假期间的限额代批",
    "南风便利",
    "本班次店长缺勤。委托当班副店长处理限额内的两张补货单，超额单交区域经理复核。交班前收回代批权。",
    "职能与纵向授权",
)
def substitution(w):
    threshold = 3000 + 100 * w.n
    delegation = w.doc(
        "值班簿", 当班副店长="季平", 休假副店长="姜云", 单笔上限=threshold, 受托人="无", 代批额度=0
    )
    req = w.doc("补货单", 茶饮=threshold - 100, 乳品=threshold + 200, 鲜食=threshold)
    result = w.doc("批复记录", 茶饮="未批", 乳品="未批", 鲜食="未批")
    if p := w.op("shift/grant", "区域经理", "委托当班代批", 人员="姜云|季平", 额度=6000):
        check(p.人员 == delegation["当班副店长"] and p.额度 <= threshold, "考勤或授权金额不符。")
        delegation.update(受托人=p.人员, 代批额度=p.额度)
    if p := w.op("shift/approve", "副店长", "批复补货单", 品类="乳品|茶饮|鲜食"):
        check(req[p.品类] <= delegation["代批额度"], "超出有效代批额度。")
        result[p.品类] = delegation["受托人"]
    if p := w.op("shift/escalate", "区域经理", "区域复核超额单", 品类="茶饮|乳品|鲜食"):
        check(req[p.品类] > threshold, "请走门店正常批复。")
        result[p.品类] = "区域经理"
    if w.op("shift/revoke", "区域经理", "收回代批权"):
        delegation.update(受托人="无", 代批额度=0)
    w.complete = result == dict(茶饮="季平", 鲜食="季平", 乳品="区域经理") and delegation["受托人"] == "无"


@ticket(
    18,
    AREA,
    "遗失工作手机后的换机交接",
    "九里花坊",
    "门店遗失手机，旧平板也已退役。在不中断收银台的情况下解除两台旧设备、换发移动工作凭证，绑定备用机并恢复当班工单。",
    "会话生命周期",
)
def device(w):
    user = w.doc("员工账户", 姓名="程岚", 移动凭证版次=7 + w.n, 已换发="否", 备用机="未绑定")
    nodes = w.doc("在线设备", 工作手机="在线", 旧平板="在线", 收银台="营业中")
    work = w.doc("当班任务", 未完成=4 + w.n, 备用机接收=0)
    if p := w.op("devices/offline", "值班主管", "终止设备会话", 设备="收银台|旧平板|工作手机"):
        check(p.设备 != "收银台", "收银台有未结账交易。")
        nodes[p.设备] = "已下线"
    if w.op("staff/renew", "人事", "换发移动凭证"):
        check(
            nodes["工作手机"] == nodes["旧平板"] == "已下线" and user["已换发"] == "否",
            "需清退旧移动会话，且不可重复换发。",
        )
        user.update(移动凭证版次=user["移动凭证版次"] + 1, 已换发="是")
    if p := w.op("devices/enrol", "值班主管", "登记备用机", 凭证版次=50):
        check(user["已换发"] == "是" and p.凭证版次 == user["移动凭证版次"], "请核对最新凭证。")
        user["备用机"] = "已绑定"
    if w.op("service/restore", "门店", "接续当班任务"):
        check(user["备用机"] == "已绑定", "尚无有效的备用设备。")
        work["备用机接收"] = work["未完成"]
    w.complete = work["备用机接收"] == 4 + w.n and nodes["收银台"] == "营业中"


@ticket(
    21,
    AREA,
    "部门拆分后的通讯录同步",
    "澜庭家居",
    "家具组迁往新零售部。保留仓储人员原岗，兼职员工只随主岗迁移一次。重建通讯录，并把迁移前的旧群停用。",
    "目录与组织范围",
)
def directory(w):
    hr = w.doc("在岗清单", 家具组=9 + w.n, 其中兼职=2, 仓储组=6, 兼职主岗="家具组")
    dept = w.doc("组织架构", 原零售部=9 + w.n, 新零售部=0, 仓储部=6)
    sync = w.doc("通讯录", 新部门人数=0, 同步方式="未同步", 原群="可用")
    if p := w.op("org/move", "人事", "调入新零售部", 来源="仓储部|原零售部", 人数=40):
        check(p.来源 == "原零售部" and p.人数 <= dept[p.来源], "来源或在岗人数不符。")
        dept[p.来源] -= p.人数
        dept["新零售部"] += p.人数
        sync["同步方式"] = "待更新"
    if p := w.op("org/sync", "信息部", "重建部门成员", 口径="所有岗位|仅主岗"):
        sync.update(
            新部门人数=dept["新零售部"] + (hr["其中兼职"] if p.口径 == "所有岗位" else 0), 同步方式=p.口径
        )
    if w.op("org/retire", "行政", "停用旧群"):
        check(
            not dept["原零售部"] and sync["新部门人数"] == hr["家具组"] and sync["同步方式"] == "仅主岗",
            "组织与通讯录人数尚不一致。",
        )
        sync["原群"] = "停用"
    w.complete = sync["原群"] == "停用" and dept["仓储部"] == 6 and sync["新部门人数"] == 9 + w.n


@ticket(
    25,
    AREA,
    "配送站交接实时订阅",
    "畅达配送",
    "旧调度台下线后，晚班台接管西线订单提醒和延误广播。补齐断线期间遗漏的通知，不得重复发送已读消息，东线保持原状。",
    "WebSocket 订阅",
)
def subscription(w):
    feed = w.doc("线路订阅", 旧台="西线", 晚班台="未开通", 通知=[], 东线="日班台")
    log = w.doc("消息中心", 末条编号=270 + w.n, 交接已读至=263, 晚班收到=0)
    if w.op("feed/remove", "调度", "撤销旧台订阅"):
        feed["旧台"] = "已下线"
    if p := w.op("feed/subscribe", "站长", "配置晚班台", 线路="东线|西线", 消息=["订单", "延误", "人事"]):
        check(feed["旧台"] == "已下线" and not log["晚班收到"], "路权未释放或交接已完成。")
        feed.update(晚班台=p.线路, 通知=p.消息)
    if p := w.op("feed/backfill", "调度", "补发未读区间", 起始编号=400, 结束编号=400):
        check(feed["晚班台"] == "西线" and set(feed["通知"]) == {"订单", "延误"}, "请核对西线的订阅范围。")
        check(
            p.起始编号 == log["交接已读至"] + 1 and p.起始编号 <= p.结束编号 <= log["末条编号"],
            "不能丢失或重复投递。",
        )
        log["晚班收到"] += p.结束编号 - p.起始编号 + 1
        log["交接已读至"] = p.结束编号
    w.complete = log["晚班收到"] == 7 + w.n and feed["东线"] == "日班台"


@ticket(
    36,
    AREA,
    "加盟店转直营的订单迁移",
    "晴港连锁",
    "海港店改为直营。只移交未履约订单和对应的售后联系人，已结算记录与会员储值仍留原加盟商。交接完成后注销临时共享。",
    "多租户隔离",
)
def migration(w):
    source = w.doc("海港加盟店", 未履约=12 + w.n, 已结算=196, 储值余额=8700, 临时共享="关闭")
    target = w.doc("直营海港店", 接收订单=0, 售后联系人=0, 已核对="否")
    w.doc("客户去重表", 两单同客户=3, 其他客户="每人一单", 范围="仅未履约订单")
    if p := w.op(
        "franchise/share", "加盟商", "创建交接范围", 共享=["未履约订单", "储值", "售后联系人", "已结算"]
    ):
        check(
            set(p.共享) == {"未履约订单", "售后联系人"} and target["已核对"] == "否", "移交范围不符合合同。"
        )
        source["临时共享"] = "开启"
    if p := w.op("franchise/import", "直营店", "接收订单与客户", 订单数=100, 客户数=100):
        check(
            source["临时共享"] == "开启" and p.订单数 == source["未履约"] and p.客户数 == p.订单数 - 3,
            "请核对移交范围及客户去重结果。",
        )
        target.update(接收订单=p.订单数, 售后联系人=p.客户数)
        source["未履约"] = 0
    if w.op("franchise/reconcile", "审计", "核对结算边界"):
        check(not source["未履约"] and source["储值余额"] == 8700 and source["已结算"] == 196, "交接未平。")
        target["已核对"] = "是"
    if w.op("franchise/end", "加盟商", "关闭临时共享"):
        check(target["已核对"] == "是", "交接未签收。")
        source["临时共享"] = "关闭"
    w.complete = target["已核对"] == "是" and source["临时共享"] == "关闭" and target["接收订单"] == 12 + w.n
