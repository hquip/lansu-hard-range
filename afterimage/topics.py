"""Synthetic audit contracts. The variables are four-valued labels, never code."""
import itertools
import operator
import re
from functools import lru_cache

# Title / scenario / three event types with two fields each / acceptance clauses.
# Each line describes the fictional case only, not a rule for a real technology.
_DATA = """
签名与委托|借来的印章|委托簿 属主 批号|验印 代签人 授权批|交付 归属人 使用批|a=e & b=d & d=f & (a=c / c=4)
并发与优惠券|午夜复账|余量 本数 版本|锁单 锁定数 读版本|入账 扣减数 写版本|c<=a & e=c & b=d & f>d
SQL 查询边界|合并后的第七行|报表 域号 最高列|查询 作用域 列数|投影 行归属 输出列|a=c & a=e & d<=b & f<=d
SSRF 访问边界|离线转运单|准入 来源区 可达级|转运 出发区 抵达级|回单 回执区 服务级|a=c & d<=b & f<=d & (e=a / e=1)
路径与文件归属|错层书库|书库 卷号 层数|编目 分卷 目录层|取件 归档卷 取件层|c=e & a=c & d<=b & f=d
对象与属性授权|换班名册|名册 租户 可写级|工单 受理户 申请级|变更 数据户 实写级|a=c & c=e & d<=b & f<=b
订单状态回滚|第二封退款信|支付 订单号 净额|冻结 引用单 余额|退款 对应单 退额|a=c & c=e & d<=b & (f=d / f=1)
XXE 引用审计|借页目录|原稿 册号 嵌套额|引用 所属册 引用深度|归并 收录册 展开深度|a=e & (a=c / c=1) & d<=b & f<=b
GraphQL 字段授权|消失的父节点|授权 领域 深度限|父项 域号 剩余级|子项 归属域 子级|a=c & e=c & d<b & f<=d
跨域与反射输出|两面接收屏|来源 站点 显示限|转写 许可站 文本级|回显 可见站 显示级|a=c & (c=e / f=1) & b>=d & (f=d / f=1)
反序列化取证|镜像对象|存档 图号 对象代|复原 图号 还原代|引用 目标图 引用代|a=c & b=d & e=a & (f=d / f<d)
模拟 RCE 回执|零点印记|标记 来源 许可档|托管 登记源 预演档|落印 追溯源 实际档|a=c & a=e & d<=b & (f=d / f=b)
文件上传与处理|暗房底片|底片 持有人 样版|复核 审核人 样版|发布 发布者 成片版|a!=c & e=a & b=d & f=d
模板渲染边界|剧场换景|版式 模板域 静态级|排版 所用域 编排级|出片 收件域 输出级|a=c & a=e & d<=b & f<=b & f>=d
JWT 声明核验|旧票新场|发券 票区 末班|查票 验票区 进站班|放行 出口区 使用班|a=c & b>d & c=e & d<f & f<=b
OAuth 与单点登录|双城通行证|申请 委托方 许可档|授权 受理方 批准档|回转 接收方 实授档|c=a & d<=b & e=a & f=d & e!=4
职能与纵向授权|代班主管|任职 部门 岗级|委派 代管部 授权级|操作 执行部 要求级|(a=c / b=4) & c=e & d<=b & f<=d
重置与会话撤销|过期的钥匙|账户 编号 现任代|变更 账户号 生效代|会话 归属号 持有代|a=c & d>b & e=c & f=d
二次查询取证|迟到的报表|录入 数据域 列限|存放 暂存域 预留列|再查 导出域 实际列|a=c & e=a & b>=d & f<=d & f<b
NoSQL 投影约束|文档的背面|集合 分区 字段级|选择 目标区 请求级|返回 记录区 字段级|a=c & e=a & d<=b & (f=d / f<d) & e!=1
LDAP 与 XPath 范围|林间索引|目录 根号 允许层|分支 所属根 起层|叶项 所属根 终层|a=c & e=c & d<=f & f<=b & c!=4
跨站请求确认|没人签收的委托|表单 持有人 意向号|复核 确认人 确认号|落账 操作人 意向号|a=c & a=e & b=d & d=f
存储型展示边界|留言墙背后|留言 社区 可见级|审核 社区 核准级|展示 接收区 展示级|a=c & d<=b & f<=d & (e=c / d=1)
DOM 状态流转|镜厅中的影子|输入 源窗 信任级|转换 窗号 转换级|视图 目标窗 需求级|(a=c / b=4) & d<=b & e=c & f=d
WebSocket 订阅授权|最后一条广播|订阅 频道 授权代|续约 所订台 续约代|投递 接收台 授权代|a=c & b<=d & e=c & f=d
HTTP 解析一致性|分岔的报文|封套 起界 终界|前台 首界 尾界|后台 首界 尾界|a<b & a=c & b=d & c=e & d=f
共享缓存隔离|隔壁的镜像|副本 分区 版本|索引 键区 登记版|命中 请求区 所需版|a=c & e=c & b=d & f<=b & e!=3
原型与继承边界|祖谱上的铅笔字|祖本 族号 缺省级|派生 所属族 自有级|读取 读取族 可见级|a=c & e=a & (f=d / f=b) & f<=d
文件包含边界|借来的章节|主卷 册号 许可层|选卷 目录册 允许层|合卷 目标册 实际层|(a=c / c=2) & d<=b & e=c & f<d
跳转归属|没有终点的车票|路票 许可站 跳数限|换乘 中转站 已用跳|到达 终站 总跳数|(c=a / c=1) & d<=b & e=a & f<=b & f>=d
API 版本治理|停运中的旧线|注册 方区 最低版|网关 分区 网关版|服务 服务区 实际版|a=c & c=e & d>=b & f>=d
第三方接口信任|外站来函|约定 供应方 数据限|收件 签收方 核定级|采纳 标称方 使用级|(a=c / c=4) & a=e & d<=b & f<=d
错误信息披露|红墨水记录|故障 归属组 可见限|整理 处理组 脱敏级|报告 接收组 披露级|a=c & d<=b & f<=d & (a=e / f=1)
资源配额|失衡的沙漏|预算 资源池 上限|预留 所属池 预留量|计量 使用池 实耗量|a=c & c=e & d<=b & f<d & c!=2
审批与支付|第三枚私印|申请 经办人 申报额|复核 审批人 批准额|出纳 支付人 付款额|a!=c & c!=e & a!=e & d<=b & f=d
多租户数据隔离|同号房间|归档 租户 分片|归集 归集户 分片|交付 收件户 目标片|a=c & e=c & b=d & f=d & a!=b
""".strip()

_BRIEFS = """
HMAC|同一枚印章被多次借出。核对委托人、代签人与物品的最终归属。
Race|柜台在同一夜结算多批优惠券。找出读到旧账或数量不符的扣减记录。
SQLi|多份报表被并入一个批次。逐行核对原始列限、查询范围与最终投影。
SSRF|转运站退回了不同级别的收据。追溯每张收据的授权来源与实际服务级别。
Path Traversal|两座书库共用编目台。逐件核对卷号和目录层级是否从头到尾一致。
IDOR Mass Assignment|临时值班员接手多租户工单。核对工单归属、请求级别与最终变更级别。
Refund|多封退款信缺少对应的冻结单号。重建顺序后区分全额退款与一单位调整。
XXE|摘录册引用了别册的页面。核对引用深度和合卷范围，注意公共册的例外。
GraphQL|同一张授权表派生了多层条目。核对每条子项是否仍在父项的授权范围内。
XSS CORS|两块接收屏轮流显示转写结果。核对站点归属，区分公开级文本与受限文本。
Deserialization|档案馆同时复原了多个版本。辨认旧引用和串入其他对象图的引用。
RCE|预演单和落印单交错到达。按登记源与授权档位核验外来标记的最终去向。
Upload|底片被反复送审。核对审核人与持有人的分工，以及发布版是否经过复核。
SSTI|剧场共用一套布景机。追踪模板域、编排级与输出级之间的约束。
JWT|跨区班车错用了不同批次的票。逐张核对验票区、进站班与允许的使用时段。
OAuth2 SSO|两城授权中心共享回转台。核对委托、受理与接收三方的关系和实授档位。
RBAC BFLA|部门主管临时代班。判断跨部门委派是否满足约定，逐项核对岗位要求。
Session|钥匙已经换代，旧会话仍留下记录。确定每次变更后有效的代号。
Second-order SQLi|旧表被暂存后再次导出。核对最终列数是否同时遵守录入与暂存规则。
NoSQL|不同分区使用同一套文档模板。核对返回记录的分区和字段层级。
LDAP XPath|目录树跨站汇总。逐条核对根目录归属和从分支到叶项的有效层级。
CSRF|申请与复核被分开存档。检查每笔落账是否仍对应同一人的同一项意向。
Stored XSS|多社区共用留言墙。区分审核通过的跨区公告与错误展示的受限留言。
DOM XSS|镜厅中的多个窗口互换显示内容。追溯输入源、转换级到目标窗之间的关系。
WebSocket|频道在续约期间仍在投递。检查每次广播所依据的订阅与生效代号。
HTTP|两台读卡机对同一卷封套各记了一份边界。找出与原封套不一致的实记。
Cache|镜像库出现同版异区的副本。检查登记区、请求区与版本要求。
Prototype|家谱的祖本值与派生值重叠。分辨实际读取的值是否符合继承约定。
LFI RFI|合订本临时借入了外册章节。核对来源、目标与嵌套层级。
Redirect|换乘票与终点票分开打印。核对中转例外、终站归属和累计跳数。
API Version|旧服务逐站退役。根据注册、网关和实际服务版本检查兼容性。
Third-party API|外站数据经过代收点再交付。追溯供应方与签收人，核对最终使用级别。
Information Disclosure|故障报告分组投递。核对脱敏级与收件组，单独识别可公开的摘要。
Quota|每个资源池都留有余量。核对申请、预留与计量三方的记录。
Approval|审批单和支付单分别归档。检查三岗分离与实付额是否同时成立。
Tenant|多个租户使用相同房间号。核对归档、归集和交付三环节的租户与分片。
""".strip().splitlines()

OPS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt, ">": operator.gt,
       "<=": operator.le, ">=": operator.ge}
SYMBOLS = "abcdef"
MODES = ("首", "尾", "次")


def term(expr):
    left, op, right = re.fullmatch(r"([a-f])(!=|<=|>=|=|>|<)([a-f1-4])", expr).groups()
    i = SYMBOLS.index(left)
    if right.isdigit():
        return lambda v: OPS[op](v[i], int(right))
    j = SYMBOLS.index(right)
    return lambda v: OPS[op](v[i], v[j])


class Topic:
    def __init__(self, number, line):
        title, name, first, middle, last, rule = line.split("|")
        self.clauses = [[term(t) for t in clause.strip("()").split(" / ")]
                        for clause in rule.split(" & ")]
        self.num = number
        self.fields = [s.split() for s in (first, middle, last)]
        pair = (number - 1) % 9
        self.modes = MODES[pair // 3] + MODES[pair % 3]
        self.weights = [(1, 2, 3), (3, 1, 2), (2, 3, 1), (3, 2, 1)][(number - 1) // 9]
        alias, brief = _BRIEFS[number-1].split("|")
        self.card = dict(id=number, title=title, name=name, alias=alias, brief=brief, fields=self.fields,
                         rule=rule, modes=self.modes, weights=self.weights)

    def legal(self, values):
        return all(any(test(values) for test in clause) for clause in self.clauses)

    @lru_cache(maxsize=36)
    def accepted(self):
        return [v for v in itertools.product(range(1, 5), repeat=6) if self.legal(v)]


TOPICS = {n: Topic(n, line) for n, line in enumerate(_DATA.splitlines(), 1)}
