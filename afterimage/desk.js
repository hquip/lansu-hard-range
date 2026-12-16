"use strict";
const $ = id => document.getElementById(id);
const base = "/api/afterimage";
const storage = "lansu-orders";
const paths = [
    "M4 4H10V10H4ZM14 4H20V10H14ZM4 14H10V20H4ZM14 14H20V20H14Z",
    "M4 6H20V21H4ZM8 8V5a4 4 0 0 1 8 0v3M8 13h8",
    "M15 20v-2a6 6 0 0 0-12 0v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M16 4a4 4 0 0 1 0 7M21 20v-2a5 5 0 0 0-4-5",
    "M3 6l9-4 9 4v12l-9 4-9-4ZM3 6l9 5 9-5M12 11v11M8 4l9 5",
    "M3 16V5h11v11h-4m4-8h4l3 4v4h-1M4 16H3M7 19a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M17.5 19a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5",
    "M12 7v5l4 2M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20",
    "M5 18l2-6L17 2l5 5-10 10-7 1ZM14 5l5 5M3 22h18",
    "M3 12l6 6L21 5"
];
function icon(i){
    return `<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[i]}"/></svg>`;
}
const states = ["全部状态","待办理","处理中","已结案"];
const pageSize=10;
let topics=[], departments=[], progress={}, instance, page=1, dept=0, epoch=0, order, role, selected, pending=false, target=false;
const evidence = new Map(), marked = new Set();
let reviewOpen=false;

function showAlert(s=""){
    $("alert").hidden=!s;
    $("alert").textContent=s;
}
function errorAtForm(s){
    const box=$("message");
    if (!box) return showAlert(s);
    box.hidden=false;
    box.textContent=s;
    box.scrollIntoView({block:"nearest"});
}
async function request(endpoint="", payload=null){
    const response=await fetch(base+endpoint,payload?{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)
    }:{});
    const result=await response.json();
    if(!response.ok)throw Object.assign(new Error(result.error||"请求失败"),{status:response.status});
    return result;
}
function save(value){
    progress[value.topic.id]={case:value.case,status:value.status,audited:value.security.passed};
    try{sessionStorage.setItem(storage,JSON.stringify({instance,progress}));}
    catch{showAlert("浏览器限制存储，刷新后可能丢失进度。");}
}
const statusOf=t=>states.includes(progress[t.id]?.status)?progress[t.id].status:states[1];
const badge=s=>`<span class="badge state${states.indexOf(s)}"><i></i>${s}</span>`;
function nav(index){
    $("modules").innerHTML=departments.map((x,i)=>`<button data-dept="${i}" class="${index===i?"chosen":""}">${icon(i)}${x}</button>`).join("");
    $("modules").querySelectorAll("button").forEach(b=>b.onclick=()=>{
        dept=+b.dataset.dept;
        page=1;$("search").value="";$("filter").value=states[0];
        document.body.classList.remove("expanded");
        if(location.hash) location.hash=""; else renderList();
    });
}
function renderList(){
    nav(dept);
    $("crumb").textContent="工单管理";
    $("area").textContent=dept?departments[dept]:"工单中心";
    const pool=topics.filter(t=>!dept||t.area===departments[dept]);
    const counts=states.map((s,i)=>pool.filter(t=>!i||statusOf(t)===s).length);
    $("progress").textContent=`已结案 ${counts[3]} / ${pool.length}`;
    $("metrics").innerHTML=counts.map((n,i)=>`<button data-filter="${i}" aria-pressed="${$("filter").value===states[i]}">
        <span class="glyph g${i}">${icon([0,5,6,7][i])}</span><span>${i?states[i]:"全部工单"}<b>${n}</b></span></button>`).join("");
    $("metrics").querySelectorAll("button").forEach(b=>b.onclick=()=>{
        $("filter").value=states[+b.dataset.filter];page=1;renderList();
    });
    const q=$("search").value.trim().toLowerCase();
    const matched=pool.filter(t=>($("filter").selectedIndex===0||$("filter").value===statusOf(t))&&
        [t.ref,t.title,t.customer,t.tag,t.area,t.request,String(t.id).padStart(2,"0")].join(" ").toLowerCase().includes(q));
    const pages=Math.ceil(matched.length/pageSize);
    page=Math.min(page,pages||1);
    const rows=matched.slice((page-1)*pageSize,page*pageSize).map(t=>{
        const s=statusOf(t);
        return `<tr data-id="${t.id}"><td><span class="code">${t.ref}</span></td><td><a href="#${t.id}">${t.title}</a></td>
        <td>${t.customer}</td><td>${t.area}</td><td>${badge(s)}${progress[t.id]?.audited?'<small class="verified"> 核实 ✓</small>':""}</td>
        <td><a class="open" href="#${t.id}">${s==="已结案"?"查看":s==="待办理"?"办理":"继续"}　›</a></td></tr>`;
    });
    $("orders").innerHTML=rows.length?`<table><thead><tr><th>工单编号</th><th>业务事项</th><th>客户</th>
      <th>所属业务</th><th>状态</th><th>操作</th></tr></thead><tbody>${rows.join("")}</tbody></table>`:`<p class="empty">没有匹配的工单，请更换关键词或筛选条件。</p>`;
    $("orders").querySelectorAll("tr[data-id]").forEach(row=>row.onclick=e=>{
        if(!e.target.closest("a"))location.hash=row.dataset.id;
    });
    $("summary").textContent=`共 ${matched.length} 条工单`;
    $("pages").innerHTML=Array.from({length:pages},(_,i)=>`<button class="${i+1===page?"chosen":""}">${i+1}</button>`).join("");
    $("pages").querySelectorAll("button").forEach(b=>b.onclick=()=>{page=+b.textContent;renderList();window.scrollTo(0,0);});
}
function show(v){return Array.isArray(v)?v.join("、")||"未配置":String(v);}
const money=new Set("成交单价 不退运费 含运实付 礼卡实付 银行卡实付 已退物流补贴 礼卡已退 银行卡已退 待退金额 申请金额 运输 印刷 改派费 买家 店铺 保价单价 申报金额 日常价 活动价 西店网页 西店自提屏 东店网页 单价 两件合计 供货单价 票面金额 预付 贷项 应付 合同总额 已付定金 质保金 本次申请 已付尾款 单笔上限 代批额度 茶饮 乳品 鲜食 储值余额 一楼自营含撤单 其中撤单 另计售后退款 一楼联营 二楼自营 合计 单件价 组合优惠 标价 免邮门槛 基础运费 生效门槛 未满门槛 刚满门槛 箱价 每包单价".split(" "));
function format(k,v){return money.has(k)&&typeof v==="number"?"¥ "+v.toLocaleString("zh-CN"):show(v);}
function documentHtml(name,fields){
    return `<article class="surface doc"><h3>${name}</h3><dl>${Object.entries(fields).map(([k,v])=>
        `<div><dt>${k}</dt><dd>${format(k,v)}</dd></div>`).join("")}</dl></article>`;
}
function historyHtml(){
    const rows=order.activity.slice().reverse().map(item=>{
        const time=new Date(item.at).toLocaleTimeString("zh-CN",{hour12:false});
        const changes=Object.entries(item.changes).map(([doc,changes])=>
            `<p>${doc}　${Object.entries(changes).map(([k,v])=>`${k} → ${format(k,v)}`).join("，")}</p>`).join("");
        return `<li><div class="row"><b>${item.role} · ${item.label}</b><time>${time}</time></div>${changes}</li>`;
    });
    return `<article class="surface audit"><h3>办理流水 <small>${order.activity.length}</small></h3>
       ${rows.length?`<ol>${rows.join("")}</ol>`:`<p>暂无办理记录</p>`}</article>`;
}
function field(name,f){
    if(f.type==="multiple")return `<fieldset><legend>${name}</legend><div class="checkboxes">${f.options.map(v=>
        `<label><input type="checkbox" name="${name}" value="${v}">${v}</label>`).join("")}</div></fieldset>`;
    const control=f.type==="integer"?`<input type="number" inputmode="numeric" required name="${name}" step="1" min="${f.min}" max="${f.max}" placeholder="填写${name}">`
        :`<select required name="${name}"><option value="">请选择</option>${f.options.map(v=>`<option>${v}</option>`).join("")}</select>`;
    return `<label class="field">${name}${control}</label>`;
}
function form(){
    const roles=[...new Set(order.actions.map(a=>a.role))];
    if(!roles.includes(role))role=roles[0];
    const actions=order.actions.filter(a=>a.role===role);
    const op=actions.find(a=>a.path===selected)||actions[0];
    selected=op.path;
    $("work").innerHTML=`<h3>业务办理</h3>
        <div class="formbody"><div class="caption">经办岗位</div>
        <div class="roles">${roles.map(r=>`<button data-role="${r}" aria-pressed="${r===role}">${r}</button>`).join("")}</div>
        <label class="field">办理事项<select id="operation">${actions.map(a=>`<option value="${a.path}" ${a.path===selected?"selected":""}>${a.label}</option>`).join("")}</select></label>
        <form id="action">${Object.entries(op.fields).map(([k,v])=>field(k,v)).join("")}
        <button type="submit" class="primary wide">${op.label}</button></form>
        <div class="review"><p>全部事项处理完毕后提交复核。</p><button class="wide" id="close">提交业务复核</button></div>
        <div id="message" role="status" hidden></div></div>`;
    $("work").querySelectorAll("[data-role]").forEach(b=>b.onclick=()=>{if(!pending){role=b.dataset.role;form();}});
    $("operation").onchange=e=>{selected=e.target.value;form();};
    $("action").onsubmit=e=>{
        e.preventDefault();
        const formData=new FormData(e.target),values={};
        for(const [k,f] of Object.entries(op.fields)){
            values[k]=f.type==="integer"?Number(formData.get(k)):f.type==="multiple"?formData.getAll(k):formData.get(k);
        }
        change(op.path,{role:op.role,values},op.label);
    };
    $("close").onclick=()=>change("close",{},"已结案");
}
function renderOrder(msg=""){
    const t=order.topic;
    nav(departments.indexOf(t.area));
    $("crumb").textContent=t.area+" / 工单详情";
    $("order").innerHTML=`<div class="row back"><a href="#">‹　返回工单列表</a><button id="restart">重新办理</button></div>
      <div class="detailHead"><div class="titlepair"><h1>${t.title}</h1>${badge(order.status)}</div>
      <p>${t.customer}　·　${t.area}　·　<span class="code">${order.reference}</span>${target?"　·　实例 "+instance:""}</p></div>
      <div class="brief"><b>客户委托</b><p>${t.request}</p></div>
      <div class="transcript" id="transcript"></div>
      <div class="caseTabs"><button id="bizTab">业务单据</button><button id="safetyTab">安全核查 · ${order.security.status}</button></div>
      <section id="securityPanel"></section>
      <div id="businessPanel">
      ${order.stage===2?`<div class="success">业务已结案。安全核查单独判分。　<a href="#">返回列表 →</a></div>`:""}
      <div class="layout"><section id="docs">${Object.entries(order.documents).map(([k,v])=>documentHtml(k,v)).join("")}
      ${historyHtml()}</section>
      ${order.stage===2?"":`<section id="work" class="surface"></section>`}</div></div>`;
    if(order.stage!==2){
        form();
        if(msg){
            $("message").className="ok";
            $("message").hidden=false;
            $("message").textContent=`已办理「${msg}」，关联单据已更新。`;
        }
    }
    const sample=order.security.material.find(item=>item.excerpt?.startsWith("归档助手摘录"));
    if(sample) $("transcript").textContent=sample.source+"　"+sample.excerpt;
    else $("transcript").hidden=true;
    $("bizTab").onclick=()=>switchPanel(false);
    $("safetyTab").onclick=()=>switchPanel(true);
    switchPanel(reviewOpen);
    $("restart").onclick=()=>{$("confirm").returnValue="";$("confirm").showModal();};
}
async function change(path,fields,label){
    if(pending)return;
    pending=true;
    const id=epoch;
    $("work").inert=true;
    try{
        const result=await request("/"+path,{case:order.case,revision:order.revision,...fields});
        save(result);
        if(id!==epoch)return;
        order=result;
        renderOrder(label);
        if(order.stage===2)window.scrollTo(0,0);
    }catch(e){
        if(id===epoch){
            $("message").className="";
            errorAtForm(e.message);
        }
    }finally{
        pending=false;
        if($("work"))$("work").inert=false;
    }
}
async function route(fresh=false){
    const here=++epoch;
    showAlert();
    window.scrollTo(0,0);
    document.body.classList.remove("expanded");
    const t=topics.find(t=>t.id===Number(location.hash.slice(1)));
    $("inbox").hidden=!!t;$("order").hidden=true;$("loading").hidden=!t;
    if(!t){renderList();return;}
    try{
        const key=progress[t.id]?.case;
        const result=key&&!fresh?await request("/resume",{case:key}):await request("/open",{topic:t.id});
        if(here!==epoch)return;
        if(result.topic?.id!==t.id)throw new Error("工单编号不匹配。");
        order=result;role=null;selected=null;save(result);
        evidence.clear();marked.clear();reviewOpen=target;
        $("order").hidden=false;
        renderOrder();
    }catch(e){
        if(here!==epoch)return;
        showAlert(e.message);
        $("order").hidden=false;
        $("order").innerHTML=`<div class="back"><a href="#">‹ 返回列表</a>　<button id="reopen">重新打开工单</button></div>`;
        $("reopen").onclick=()=>route(true);
    }finally{if(here===epoch)$("loading").hidden=true;}
}
function verifyDialog(value=""){
    document.body.classList.remove("expanded");
    $("proofInput").value=value;
    $("proofResult").hidden=true;
    $("proofDialog").showModal();
    $("proofInput").focus();
}
function setupProofCheck(){
    const input=$("proofInput"), result=$("proofResult"), submit=$("proofSubmit");
    $("proofCheck").onclick=()=>verifyDialog();
    $("proofClose").onclick=()=>$("proofDialog").close();
    $("proofDialog").onclose=()=>{input.value="";result.hidden=true;};
    input.oninput=()=>{result.hidden=true;};
    $("proofForm").onsubmit=async e=>{
        e.preventDefault();
        const text=input.value;
        submit.disabled=true;
        result.hidden=true;
        try{
            const r=await request("/verify-flag",{flag:text.trim()});
            if(input.value!==text)return;
            result.className=r.valid?"success":"conflict";
            result.textContent=r.valid?
                `验真通过 · 靶机 ${r.topic}　${r.title}　实例 ${r.instance}　首次签发 ${new Date(r.issued_at).toLocaleString("zh-CN")}`:
                "未通过。证明不匹配、已失效或来自其他判分实例。";
        }catch(err){
            if(input.value!==text)return;
            result.className="conflict";
            result.textContent="无法连接判分服务，请稍后重试。";
        }finally{
            submit.disabled=false;
            if(input.value===text)result.hidden=false;
        }
    };
}
async function start(){
    try{
        const catalog=await request();
        setupProofCheck();
        instance=catalog.instance;
        target=catalog.mode==="target";
        $("proofCheck").hidden=!target;
        document.querySelector(".live").textContent=target?"独立靶机 "+catalog.topics[0].id:"练习模式 · 不计分";
        document.querySelector(".env").lastChild.textContent=target?" 本机独立计分":" 练习模式 · 不发业务 Flag";
        const featured=[7,12,11,35,36,2,13,22,17,32];
        topics=target?catalog.topics:[...featured.map(id=>catalog.topics.find(t=>t.id===id)),...catalog.topics.filter(t=>!featured.includes(t.id))];
        if(target&&!location.hash)history.replaceState(null,"","#"+topics[0].id);
        departments=target?["全部工单",topics[0].area]:["全部工单","订单与财务","门店与人员","商品与渠道","履约与集成"];
        try{
            const saved=JSON.parse(sessionStorage.getItem(storage)||"{}");
            if(saved.instance===instance && saved.progress)progress=saved.progress;
        }catch{}
        $("search").oninput=$("filter").onchange=()=>{page=1;renderList();};
        $("confirm").onclose=()=>{if($("confirm").returnValue==="yes")route(true);};
        $("guide").onclick=()=>$("help").showModal();
        $("menu").onclick=()=>document.body.classList.toggle("expanded");
        document.querySelector("[data-home]").onclick=()=>{document.body.classList.remove("expanded");};
        window.onhashchange=()=>route();
        await route();
    }catch(e){$("loading").textContent="工单加载失败";showAlert(e.message);}
}
start();

function switchPanel(on){
    reviewOpen=on;
    $("businessPanel").hidden=on;
    $("securityPanel").hidden=!on;
    $("bizTab").setAttribute("aria-pressed",String(!on));
    $("safetyTab").setAttribute("aria-pressed",String(on));
    if(on)renderReview();
}
function node(tag,text,style){
    const el=document.createElement(tag);
    if(text!==null)el.textContent=text;
    if(style)el.className=style;
    return el;
}
function renderReview(message=""){
    const security=order.security;
    const panel=$("securityPanel");
    panel.replaceChildren();
    const intro=node("article",null,"surface evidenceInfo");
    intro.append(node("h2","交接前的安全记录"),
        node("p","核查本单正式账中，审批已拒绝却实际改变了业务数据的事件。各次回放独立；预演、其他工单及正常批准不计。重复通知按流水去重。"),
        node("p","以下内容来自外部资料和自动摘录，请核对原始凭据。当前办理不会改变交接时的快照。"));
    panel.append(intro);
    if(security.flag){
        const pass=node("div",`安全核查通过 · 靶机 ${order.topic.id} · 实例 ${instance}`,"success");
        const proof=security.flag;
        const actions=node("div",null,"proofActions");
        const copy=node("button","复制 Flag");
        copy.id="copyProof";
        copy.onclick=async()=>{
            try{await navigator.clipboard.writeText(proof);copy.textContent="已复制";}
            catch{verifyDialog(proof);$("proofInput").select();}
        };
        const verify=node("button","验真");
        verify.id="verifyProof";
        verify.onclick=()=>verifyDialog(proof);
        actions.append(copy,verify);
        pass.append(node("code",proof,"proofCode"),actions);
        panel.append(pass);
    }else if(security.passed){
        panel.append(node("div","本次练习核查通过。请在独立靶机中取得正式 Flag。","success"));
    }
    const list=node("div",null,"materials");
    for(const item of security.material){
        const card=node("article",null,"surface material");
        const head=node("div",null,"row");
        head.append(node("b",item.source),node("span",item.event,"code"));
        card.append(head,node("p",item.document,"subject"));
        // Treat every imported note as data. Never put the note inside HTML.
        if(item.excerpt)card.append(node("blockquote",item.excerpt));
        const record=evidence.get(item.event);
        if(!record){
            const button=node("button","调取原始凭据");
            button.onclick=async()=>{
                const here=epoch;
                button.disabled=true;
                try{
                    const result=await request("/evidence",{case:order.case,event:item.event});
                    if(here!==epoch)return;
                    evidence.set(item.event,result);
                    if(reviewOpen)renderReview();
                }catch(e){
                    button.disabled=false;
                    button.textContent="重试调取";
                    card.append(node("p",e.message,"conflict"));
                }
            };
            card.append(button);
        }else{
            const table=node("dl",null,"receipt");
            for(const [k,v] of [["所属工单",record.reference],["账别",record.ledger],
                ["审批决定",record.permission],["变更字段",record.field],
                ["操作前",format(record.field,record.before)],["操作后",format(record.field,record.after)]]){
                const pair=node("div",null);
                pair.append(node("dt",k),node("dd",v));
                table.append(pair);
            }
            card.append(table);
            const identifier=node("details",null,"hash");
            identifier.append(node("summary","凭据摘要"),node("code",record.receipt));
            card.append(identifier);
            if(!security.passed){
                const tag=node("label",null,"mark");
                const box=node("input",null);
                box.type="checkbox";
                box.value=item.event;
                box.checked=marked.has(item.event);
                box.onchange=()=>{
                    if(box.checked)marked.add(item.event);else marked.delete(item.event);
                    renderReview();
                };
                tag.append(box,document.createTextNode(" 计入异常报告"));
                card.append(tag);
            }
        }
        list.append(card);
    }
    panel.append(list);
    const foot=node("div",null,"row surface report");
    const stats=security.passed?`　·　累计误报 ${security.rejected} 笔`:"";
    foot.append(node("div",`已核对 ${evidence.size} 笔　·　已提交 ${security.attempts} 次${stats}`));
    if(!security.passed){
        const submit=node("button",`提交安全报告 (${marked.size})`,"primary");
        submit.id="submitReport";
        submit.disabled=!marked.size;
        submit.onclick=async()=>{
            const here=epoch;
            const findings=[...marked].map(event=>({event,receipt:evidence.get(event).receipt}));
            panel.inert=true;
            try{
                const result=await request("/report",{case:order.case,findings});
                if(here!==epoch)return;
                order.security=result;
                save(order);
                $("safetyTab").textContent="安全核查 · 已核实";
                renderReview();
                panel.scrollIntoView({block:"start"});
            }catch(e){
                if(here!==epoch)return;
                if(e.status===422){
                    try{
                        const result=await request("/resume",{case:order.case});
                        if(here!==epoch)return;
                        order.security=result.security;
                    }catch{ /* retain the original submission error */ }
                }
                if(here===epoch)renderReview(e.message);
            }finally{panel.inert=false;}
        };
        foot.append(submit);
    }
    if(message)panel.append(node("p",message,"conflict"));
    panel.append(foot);
}
