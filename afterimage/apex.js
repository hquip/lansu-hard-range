"use strict";
const $ = id=>document.getElementById(id);
const pad = x=>String(x).padStart(2,"0");
const stages = ["四轨校时","异常追溯","双轮复测"];
const sets = [
    ["全部",[]],
    ["身份与权限",[1,6,9,15,16,17,18,25,36]],
    ["解析与数据",[3,5,8,11,13,14,19,20,21,29]],
    ["客户端与协议",[4,10,12,22,23,24,26,27,28,30]],
    ["业务与治理",[2,7,31,32,33,34,35]]
];
let catalog, data, draft, group = 0, turn = 0, round = 0;
let progress = {};
const base = "/api/afterimage";
const storage = "afterimage-apex";
function note(s="") {
    $("notice").hidden=!s;
    $("notice").textContent=s;
    if (s) $("notice").scrollIntoView({block:"nearest"});
}
async function api(path,fields) {
    const r=await fetch(base+(path?"/"+path:""),path?{method:"POST",
        headers:{"Content-Type":"application/json"},body:JSON.stringify(fields)}:{});
    const body=await r.json();
    if (!r.ok) throw new Error(body.error || `请求失败 (${r.status})`);
    return body;
}
function save(){
    progress[data.topic.id]={case:data.case,stage:data.stage,draft};
    try { sessionStorage.setItem(storage,JSON.stringify({instance:catalog.instance,progress})); }
    catch { note("浏览器未提供会话存储。刷新将丢失当前草稿。"); }
}
function library(){
    const done = catalog.topics.filter(t=>progress[t.id]?.stage===4).length;
    $("meter").innerHTML=`<div class="row"><span class="muted">已结案</span><strong>${pad(done)} <small>/ 36</small></strong></div>
    <div class="bars">${catalog.topics.map(t=>`<i class="s${Number(progress[t.id]?.stage)||0}"></i>`).join("")}</div>`;
    $("groups").innerHTML=sets.map(([k],i)=>`<button data-set="${i}" aria-pressed="${i===group}">${k}</button>`).join("");
    $("groups").querySelectorAll("button").forEach(b=>b.onclick=()=>{group=+b.dataset.set;library();});
    const word=$("search").value.trim().toLowerCase();
    const list=catalog.topics.filter(t=>(!group||sets[group][1].includes(t.id)) &&
        `${pad(t.id)} ${t.title} ${t.name} ${t.alias}`.toLowerCase().includes(word));
    $("cards").innerHTML=list.map(t=>{
        const stage=Number(progress[t.id]?.stage)||0;
        return `<a class="ticket ${stage===4?"won":""}" href="#${pad(t.id)}">
        <div class="row"><span class="num"># ${pad(t.id)}</span>
        <span class="state">${stage===4?"✓ 已结案":stage?pad(stage)+" "+stages[stage-1]:"极难"}</span></div>
        <h2>${t.name}</h2><div class="row"><span class="muted">${t.title}</span><strong>↗</strong></div></a>`;
    }).join("") || "<p class='muted'>没有匹配的案卷。试试其他关键词或分类。</p>";
}
async function navigate(fresh=false){
    const token=++turn;
    note();
    const n=Number(location.hash.slice(1));
    const t=catalog.topics.find(x=>x.id===n);
    $("classic").hidden=!!t;
    $("catalog").hidden=!t;
    $("new").hidden=!t;
    $("library").hidden=!!t;
    $("mission").hidden=true;
    $("loading").hidden=!t;
    window.scrollTo(0,0);
    if (!t) { library(); return; }
    const prior=progress[n];
    $("new").disabled=true;
    try {
        const reload=!fresh && prior?.case;
        const res=await (reload?api("resume",{case:prior.case}):api("open",{topic:n}));
        if (turn!==token) return;
        if (res.topic?.id!==n) throw new Error("案卷编号不符，请重新出题。");
        data=res;
        draft=reload?prior.draft||{}:{};
        save(); render(Math.min(res.stage,3));
    } catch(e) {if (turn===token) note(e.message);}
    finally { if (turn===token) { $("loading").hidden=true;$("new").disabled=false; } }
}
async function grade(key, body){
    const token=turn, button=$("grade");
    button.disabled=true;
    note();
    try{
        const res=await api(key,{case:data.case,...body});
        if (token!==turn) return;
        data=res;
        save(); render(Math.min(res.stage,3));
    } catch(e) {if (turn===token) note(e.message);}
    finally {button.disabled=false;}
}
function render(which){
    round=which;
    const t=data.topic;
    const win=data.stage===4;
    $("mission").hidden=false;
    $("mission").innerHTML=`<div class="brief">
      <div class="micro">APEX ${pad(t.id)}　 /　 ${data.case.slice(0,8).toUpperCase()}</div>
      <h1>${t.name}</h1><p class="muted">${t.title}　·　极难　 /　 ${t.brief}</p></div>
      <nav>${stages.map((x,i)=>`<button data-step="${i+1}" ${data.stage<=i?"disabled":""}
      class="${which===i+1?"active":""}"><b>${pad(i+1)}</b>${x} ${data.stage>i+1?"✓":""}</button>`).join("")}
      <span id="status">${win?"已结案":`${data.stage-1} / 3 通过`}</span></nav>
      ${win?`<div class="result">结案凭证 <code>${data.flag}</code><a href="#">返回题库 ↗</a></div>`:""}
      <section id="task"></section>`;
    document.querySelectorAll("[data-step]").forEach(b=>b.onclick=()=>{note();render(+b.dataset.step);});
    if (which===1) clockDesk(); else evidenceDesk();
    window.scrollTo(0,0);
}
function number(k){return k?`<span class="tone b${k}">${k}</span>`:"·";}
function clockDesk(){
    const {lanes,tape}=data.clock;
    const history=data.history;
    const locked=!!history;
    const w=data.topic.weights;
    const opt=step=>`<option value="">拍号</option>`+tape.filter(t=>t.tick%step===0)
        .map(t=>`<option value="${t.tick}">${pad(t.tick)}</option>`).join("");
    $("task").innerHTML=`<div class="grid missiongrid"><section class="panel">
        <div class="panelhead"><h2>原始卡带</h2><span class="tag">色号 / 脉冲</span></div>
        <p class="hint">${catalog.apex[0]}</p>
        <table id="tubes"><thead><tr>${Object.keys(lanes).map(k=>`<th>${k} 轨</th>`).join("")}</tr></thead>
        <tbody>${lanes.A.map((_,i)=>`<tr>${Object.values(lanes).map(l=>l[i]).map(c=>
            `<td id="cell${c.id}"><small>${c.id}</small> ${number(c.band)} / ${c.pulse}</td>`).join("")}</tr>`).join("")}</tbody></table>
        <div class="scratch">
        <div class="row"><h3>排入时间线</h3><span id="length"></span></div>
        <div class="actions">${[..."ABCD"].map(k=>`<button id="plus${k}">+ ${k}</button>`).join("")}
        <button id="undo">撤销</button></div>
        <input id="order" aria-label="四轨顺序" maxlength="48" placeholder="输入 24 个 A、B、C、D" spellcheck="false" autocomplete="off">
        <div class="muted" id="weight">每组合计 = ${w[0]} × 首拍脉冲 + ${w[1]} × 次拍脉冲 + ${w[2]} × 末拍脉冲</div>
        </div>
        <div class="controls"><label>色号错误<select id="band">${opt(1)}</select></label>
        <label>合计错误<select id="total">${opt(3)}</select></label>
        <button class="go" id="grade">${locked?"已通过":"提交校时"}</button></div>
      </section>
      <section class="panel">
        <div class="panelhead"><h2>受损记录</h2><span class="tag">24 BEATS</span></div>
        <p class="hint">每格依次显示拍号和现场色号，下方是草稿卡号与推算色号。圆点表示缺失。合计列上方是现场读数，下方是草稿读数。</p>
        <table id="meterTable"><thead><tr><th>首拍</th><th>次拍</th><th>末拍</th><th>合计</th></tr></thead><tbody id="ticks"></tbody></table>
      </section></div>`;
    for(const k of ["band","total","order"]){
        $(k).value=history?.[k]||draft[k]||"";
        $(k).disabled=locked;
        $(k).oninput=paint;
    }
    function append(value){$("order").value=value;paint();}
    function paint(){
        const s=$("order").value.toUpperCase().replace(/[^ABCD]/g,"").slice(0,24);
        if (s!==$("order").value) $("order").value=s;
        const used={A:0,B:0,C:0,D:0};
        const cards=[...s].map(k=>lanes[k][used[k]++]);
        const over=Object.values(used).some(v=>v>6);
        const band=+$("band").value,total=+$("total").value;
        $("length").textContent=over?"单轨最多 6 张":`${s.length} / 24`;
        for (const k in used){
            $("plus"+k).disabled=locked||used[k]>=6||over;
            lanes[k].forEach((c,i)=>$("cell"+c.id).className=i<used[k]?"spent":i===used[k]?"head":"");
        }
        $("undo").disabled=locked||!s;
        $("grade").disabled=locked||s.length!==24||!band||!total||over;
        $("ticks").innerHTML=Array.from({length:8},(_,i)=>{
            const sub=cards.slice(i*3,i*3+3);
            const acc=sub.length===3&&sub.every(Boolean)?sub.reduce((v,c,j)=>v+c.pulse*w[j],0):"—";
            return `<tr>${tape.slice(i*3,i*3+3).map((t,j)=>`<td class="${band===t.tick?"picked":""}">
            <small>${pad(t.tick)}</small> ${number(t.band)}<div>${sub[j]?`${sub[j].id} ${number(sub[j].band)}`:"—"}</div></td>`).join("")}
            <td class="${total===3*i+3?"picked":""}">${tape[i*3+2].total}<div>${acc}</div></td></tr>`;
        }).join("");
        if (!locked){Object.assign(draft,{order:s,band,total});save();}
    }
    for (const k of "ABCD") $("plus"+k).onclick=()=>append($("order").value+k);
    $("undo").onclick=()=>append($("order").value.slice(0,-1));
    $("grade").onclick=()=>grade("clock",{order:draft.order,band:draft.band,total:draft.total});
    paint();
}

function evidenceDesk(){
    const t=data.topic, later=round===3, locked=data.stage>round;
    const labels=["ab","cd","ef"];
    const rules=t.rule.replaceAll("<","&lt;").replaceAll(">","&gt;");
    const proof=`<section class="panel contract">
        <div class="panelhead"><h2>本卷约定</h2><span class="tag">${t.title}</span></div>
        <div class="mapping">${t.fields.map(([name,x,y],i)=>`<div><b>${name}</b>
        <span><em>${labels[i][0]}</em> ${x}</span><span><em>${labels[i][1]}</em> ${y}</span></div>`).join("")}</div>
        <div class="formula">${rules}</div>
        <p class="hint">整条约定成立才算正常。&amp; 代表同时满足，括号内 / 代表至少满足一项。规则仅适用于本卷。</p>
        <p class="hint">${catalog.apex[1]}</p>
        <div class="modes">${(later?data.modes:[t.modes]).map((m,i)=>`<span>${["O 原","X 左","Y 右"][i]}　<b>${m[0]} → ${m[1]}</b></span>`).join("")}</div>
    </section>`;
    const log=`<section class="panel stream">
        <div class="panelhead"><h2>校正后的时间线</h2><span class="tag">按拍号处理</span></div>
        <table><thead><tr><th>拍</th><th>卡</th><th>事件</th><th>入槽</th><th>出槽</th><th>字段值</th><th>结果</th></tr></thead><tbody>
        ${data.rows.map((r,i)=>`<tr><td>${pad(i+1)}</td><td><button class="idkey" data-id="${r.id}" ${locked?"disabled":""}>${r.id}</button></td>
        <td>${t.fields[r.role][0]}</td><td>${r.src||"·"}</td><td>${r.dst||"·"}</td>
        <td>${labels[r.role][0]}${r.values[0]}　${labels[r.role][1]}${r.values[1]}</td>
        <td class="${r.live===false?"t3":""}">${r.role===2?(r.live?"实记":"预演"):"·"}</td></tr>`).join("")}
        </tbody></table>
    </section>`;
    const inputs=later?`<div class="panelhead"><h2>复测与最小修正</h2></div>
        <p class="hint">${catalog.apex[2]}</p>
        <p class="hint">已确认的原轮异常链<br><code>${data.chains.join("　")}</code></p>
        <p class="hint">按时间填写两轮异常终点卡号，空格分隔。开关里的 OA1 代表原轮 A1，X 和 Y 分别代表左轮和右轮。</p>
        <div class="fields">
          <label>X 左轮<input id="left" maxlength="64" placeholder="例如 A1 C4 …" autocomplete="off"></label>
          <label>Y 右轮<input id="right" maxlength="64" placeholder="例如 D1 B2 …" autocomplete="off"></label>
        </div>
        <div id="switches">${Object.entries(data.switches).map(([k,items])=>
            `<label><input type="checkbox" value="${k}"><b>${k}</b> <span>${items.join(" ")}</span></label>`).join("")}</div>`
        :`<div class="panelhead"><h2>异常实记链</h2><span class="tag">起点 → 中继 → 终点</span></div>
        <p class="hint">按终点拍号递增排列。每条链由三个卡号组成，格式如 A1-B2-C3，多条用空格分隔。可直接点时间线中的卡号。</p>
        <div class="fields"><textarea id="chains" rows="4" maxlength="160" aria-label="异常实记链"
          spellcheck="false" placeholder="输入异常链，或依次点选三张卡"></textarea></div>`;
    $("task").innerHTML=`<div class="grid evidence">${log}
        <section>${proof}<section class="panel answer">${inputs}
          <div class="controls"><button id="erase">撤销一张卡</button>
          <button class="go" id="grade">${locked?"已通过":later?"核验并结案":"提交追溯"}</button></div></section>
          ${data.flag&&later?`<details open><summary>结案复盘 · 三轮异常路径</summary>${data.reports.map((paths,i)=>
          `<p>${"OXY"[i]}　${paths.map(p=>p.join(" → ")).join("　/　")}</p>`).join("")}</details>`:""}
        </section></div>`;
    const fields=later?["left","right"]:["chains"];
    let target=fields[0];
    const picks=[...document.querySelectorAll("#switches input")];
    const split=k=>$(k).value.trim().toUpperCase().split(/[\s,，]+/u).filter(Boolean);
    function update(){
        const picked=picks.filter(p=>p.checked).map(p=>p.value);
        $("grade").disabled=locked||fields.some(k=>!split(k).length)||(later&&!picked.length);
        $("erase").disabled=locked||!$(target).value.trim();
        if (!locked){
            for (const k of fields) draft[k]=$(k).value;
            if (later) draft.switches=picked;
            save();
        }
    }
    for (const k of fields){
        const answer=locked?(later?data.reports[k==="left"?1:2].map(c=>c[2]):data.chains):null;
        $(k).value=answer?answer.join(" "):draft[k]||"";
        $(k).disabled=locked;
        $(k).onfocus=()=>{target=k;update();};
        $(k).oninput=update;
    }
    for (const p of picks){
        p.checked=(data.best||draft.switches||[]).includes(p.value);
        p.disabled=locked;p.onchange=update;
    }
    function edit(id){
        const tokens=$(target).value.toUpperCase().match(/[ABCD][1-6]/g)||[];
        if (id) tokens.push(id);else tokens.pop();
        $(target).value=tokens.map((x,i)=>(i===0?"":later||i%3===0?" ":"-")+x).join("");
        update();
    }
    document.querySelectorAll(".idkey").forEach(b=>b.onclick=()=>edit(b.dataset.id));
    $("erase").onclick=()=>edit(null);
    $("grade").onclick=()=>later?grade("audit",{left:split("left"),right:split("right"),
        switches:picks.filter(p=>p.checked).map(p=>p.value)}):grade("trace",{chains:split("chains")});
    update();
}
async function boot(){
    try{
        catalog=await api("");
        try{
            const saved=JSON.parse(sessionStorage.getItem(storage)||"{}");
            if (saved.instance===catalog.instance && saved.progress) progress=saved.progress;
        }catch{}
        $("rules").innerHTML=catalog.apex.map((s,i)=>`<h3>${pad(i+1)}　${stages[i]}</h3><p>${s}</p>`).join("");
        $("search").oninput=library;
        $("new").onclick=()=>{$("reset").returnValue="";$("reset").showModal();};
        $("reset").onclose=()=>{if($("reset").returnValue==="yes") navigate(true);};
        $("help").onclick=()=>$("manual").showModal();
        window.onhashchange=()=>navigate();
        await navigate();
    }catch(e){$("loading").textContent="题库加载失败，请刷新。";note(e.message);}
}
boot();
