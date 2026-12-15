"use strict";
const $ = id => document.getElementById(id);
const base = "/api/afterimage";
const storeKey = "lansu-afterimage-v1";
let state, rules, draft, busy = false;

function note(message = "") {
    $("notice").hidden = !message;
    $("notice").textContent = message;
    if (message) $("notice").scrollIntoView({block:"nearest"});
}
function save() {
    try { sessionStorage.setItem(storeKey, JSON.stringify({case: state.case, ...draft})); }
    catch { $("status").textContent = "本次进度仅存于页面"; }
}
function readDraft() {
    try { return JSON.parse(sessionStorage.getItem(storeKey)) || {}; }
    catch { return {}; }
}
async function request(action, data) {
    const res = await fetch(base + (action ? "/" + action : ""), action ? {
        method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
    } : {});
    const body = await res.json();
    if (!res.ok) throw new Error(body.error || `请求失败 (${res.status})`);
    return body;
}
async function openCase(action, data, saved = {}) {
    if (busy) return;
    busy = true;
    note();
    $("new").disabled = true;
    $("status").textContent = action === "new" ? "正在检查唯一解" : "核验中";
    try {
        state = await request(action, data);
        if (action === "new" || action === "resume") {
            draft = {links:{}, stale:"", order:"", source:"", run:"", slot:"", probe:0};
            if (saved.case === state.case) {
                for (const row of state.archive.records) {
                    const target = saved.links?.[row.id];
                    if (row.raw.includes(null) && state.archive.bag.includes(target)) draft.links[row.id] = target;
                }
                if (Number.isInteger(saved.probe) && state.archive.probes[saved.probe]) draft.probe = saved.probe;
                if (typeof saved.order === "string" && /^[XYZ]{0,18}$/.test(saved.order)) draft.order = saved.order;
                for (const k of ["stale","source","run","slot"]) {
                    if (typeof saved[k] === "string" && /^[A-Z0-9]{1,3}$/.test(saved[k])) draft[k] = saved[k];
                }
            }
        }
        if (state.stage >= 2) Object.assign(draft,{links:state.links, stale:state.stale});
        if (state.stage === 3) Object.assign(draft,{order: state.order, ...state.proof});
        save();
        show(state.stage === 1 ? 1 : 2);
    } catch (e) {
        note(e.message);
        if (!state) $("title").textContent = "请重新开卷";
    } finally {
        busy = false;
        $("new").disabled = false;
        $("status").textContent = state ? `${state.stage-1} / 2 已完成` : "等待开卷";
    }
}
function select(key, items, value, disabled = false, text = "—") {
    const label = {source:"写入卡",run:"落印卡",slot:"槽 ID",stale:"旧快照"}[key] || "缺失引用 "+key.slice(3);
    return `<select id="${key}" aria-label="${label}" ${disabled?"disabled":""}>
        <option value="">${text}</option>${items.map(x=>`<option ${x===value?"selected":""}>${x}</option>`).join("")}</select>`;
}
function drawSignal() {
    const seed = [...state.case].map(x=>parseInt(x,16));
    let bars = "";
    for (let i=0;i<92;i++) {
        const h = 1 + (seed[i%32]+1) * (1+Math.sin(i*.23)) * (i<46?.8:1.3);
        bars += `<path d="M${4*i+1} ${48-h}v${2*h}" stroke="${i<64?"#e9a459":"#58646d"}" stroke-width="2"/>`;
    }
    $("signal").innerHTML = bars;
}
function show(tab) {
    note();
    $("serial").textContent = `AFTERIMAGE   /   CASE ${state.case.slice(0,8).toUpperCase()}`;
    $("tab1").classList.toggle("active",tab===1);
    $("tab2").classList.toggle("active",tab===2);
    $("tab2").disabled = state.stage < 2;
    $("title").textContent = tab===1 ? "失真的快照" : "迟到的回执";
    $("story").textContent = tab===1
        ? "03:17，归档机掉电。补齐九处引用，在九条回放里找出唯一一条旧记录。"
        : "03:18，三台记录器恢复。还原十八拍顺序，确认哪一枚外来标记真正落印。";
    drawSignal();
    if (tab === 1) archiveDesk(); else reelDesk();
    window.scrollTo(0,0);
}

// Only the visible graph and player choices are available to this local notebook.
function cursor(start) {
    const objects = Object.fromEntries(state.archive.records.map(o=>[o.id,o]));
    const odd = new Set();
    let pos = start;
    return direction => {
        const o = objects[pos];
        const side = (direction === "R") ^ odd.has(pos) ^ (o.version === 1);
        if (odd.has(pos)) odd.delete(pos); else odd.add(pos);
        pos = o.raw[side] || draft.links[pos];
        return objects[pos];
    };
}
function objects(locked) {
    const rows = state.archive.records.map(o => {
        const cells = o.raw.map(x=>`<td>${x || select("ref"+o.id,state.archive.bag,draft.links[o.id],locked,"?")}</td>`).join("");
        return `<tr><td>${o.id}</td><td class="v">v${o.version}</td><td class="t${o.tone}">◆ ${o.tone}</td>${cells}</tr>`;
    });
    return `<table id="objects"><thead><tr><th>ID</th><th>版本</th><th>音色</th><th>字段 1</th><th>字段 2</th></tr></thead>
            <tbody>${rows.join("")}</tbody></table>`;
}
function probeLine(p) {
    const step = cursor(p.start);
    const visited = [p.start];
    let tones = "", conflict = false;
    for (const move of p.path) {
        const dest = step(move);
        if (!dest) break;
        const logged = p.tones[tones.length];
        if (logged !== "?" && logged !== dest.tone) conflict = true;
        visited.push(dest.id);
        tones += dest.tone;
    }
    const count = new Set(visited).size;
    const done = tones.length === p.path.length;
    if (count > p.distinct || (done && count !== p.distinct)) conflict = true;
    return {visited, tones, count, done, conflict};
}
function examine() {
    const used = Object.values(draft.links);
    $("bag").innerHTML = `<span>引用袋</span>` + state.archive.bag.map(x=>{
        const n = used.filter(y=>y===x).length;
        return `<b class="${n>1?"dup":n?"used":""}">${x}${n>1?" ×"+n:""}</b>`;
    }).join("");
    const p = state.archive.probes[draft.probe];
    const result = probeLine(p);
    const verdict = result.conflict ? "与记录冲突" : result.done ? "与记录相符" : "遇到缺失引用";
    $("inspect").innerHTML = `<div class="row"><span>${p.id} · 草稿回放</span><span class="${result.conflict?"bad":result.done?"ok":"muted"}">${verdict}</span></div>
    <strong>${result.visited.join(" → ")}${result.done?"":" → ?"}</strong>
    <span class="muted">实测音轨 ${result.tones||"—"}　去重 ${result.count} / ${p.distinct}</span>`;
    document.querySelectorAll("#probes tr[data-i]").forEach(row=>row.classList.toggle("chosen",+row.dataset.i===draft.probe));
    $("restore").disabled = state.stage>1 || !draft.stale || new Set(used).size!==9;
    save();
}
function archiveDesk() {
    const a = state.archive, locked = state.stage > 1;
    const rows = a.probes.map((p,i)=>`<tr data-i="${i}">
      <td><button class="jump" aria-label="回放 ${p.id}">${p.id}</button></td><td>${p.start}</td>
      <td>${p.path}</td><td>${p.tones}</td><td>${p.distinct}</td></tr>`).join("");
    $("board").innerHTML = `${locked?`<div class="result">归档已修复 <code>${state.restore_flag}</code><button id="back">查看回执 →</button></div>`:""}
    <div class="grid">
      <section class="panel">
        <div class="panelhead"><h2>对象档案</h2><span class="tag">FOLD / 2</span></div>
        <p class="hint">v1 先右后左，v2 先左后右。引用袋中的 ID 各用一次。</p>
        ${objects(locked)}<div class="bag" id="bag"></div>
      </section>
      <section class="panel">
        <div class="panelhead"><h2>探针回放</h2><span class="tag">09 TRACES</span></div>
        <p class="hint">每条独立起步。同一对象第 2、4、6… 次离开时左右互换。<br>音轨不含起点，去重含起点，? 代表丢帧。点编号试走。</p>
        <table id="probes"><thead><tr><th>编号</th><th>起点</th><th>方向</th><th>音轨</th><th>去重</th></tr></thead>
        <tbody>${rows}</tbody></table>
        <div class="inspect" id="inspect"></div>
        <div class="controls"><label>旧快照 ${select("stale",a.probes.map(p=>p.id),draft.stale,locked,"选择")}</label>
        <button class="go" id="restore">${locked?"已核验":"核验档案 →"}</button></div>
      </section>
    </div>
    <details><summary>推理提示 · 先从哪里开始？</summary><p>先找首拍音色还在的行。若某行的第一个落点还未知，试着按音色缩小候选集。即使音色相同，两个 ID 的离开次数也必须分开记。</p></details>`;
    if (locked) $("back").onclick = ()=>show(2);
    document.querySelectorAll("#objects select").forEach(s=>s.onchange=()=>{
        const id = s.id.slice(3);
        if (s.value) draft.links[id] = s.value; else delete draft.links[id];
        examine();
    });
    document.querySelectorAll("#probes tr[data-i]").forEach(row=>row.onclick=()=>{
        draft.probe = +row.dataset.i;
        examine();
    });
    $("stale").onchange = e=>{draft.stale=e.target.value;examine();};
    $("restore").onclick = ()=>openCase("restore",{case:state.case, links:draft.links, stale:draft.stale});
    examine();
}

function preview() {
    const r = state.reel, step = cursor(r.start), offset = {X:0,Y:0,Z:0};
    const stash = new Map(), trace = [], effects = [];
    let valid = true;
    for (const name of draft.order) {
        const card = r.lanes[name]?.[offset[name]++];
        if (!card) {valid=false; break;}
        const node = step(card.move);
        const before = stash.get(node.id);
        if (["IN","SYS"].includes(card.op)) stash.set(node.id,card.id);
        if (card.op==="RUN" || card.op==="CLR") stash.delete(node.id);
        if (before && ["RUN","SIM"].includes(card.op))
            effects.push(`${before} → ${card.id} @${node.id} ${card.op==="SIM"?"预演":"落印"}`);
        trace.push({id:card.id,slot:node.id,tone:node.tone,busy:Number(!!before),depth:stash.size});
    }
    $("tapeRows").innerHTML = r.tape.map((row,i)=>{
        const now = trace[i];
        const cells = ["tone","busy","depth"].map(k=>{
            const v = row[k];
            const cls = v===null?"faded":!now?"":v===now[k]?"ok":"bad";
            return `<td class="${cls}">${v??"·"}${now?" / "+now[k]:""}</td>`;
        });
        return `<tr class="${i===trace.length?"live":""}"><td>${String(row.tick).padStart(2,"0")}</td>
            <td>${now?now.id+" @"+now.slot:"—"}</td>${cells.join("")}</tr>`;
    }).join("");
    for (const [name,cards] of Object.entries(r.lanes)) {
        cards.forEach((c,i)=>$(c.id).className = i<offset[name]?"past":i===offset[name]?"next":"");
        $("add"+name).disabled = !valid || offset[name]>=6 || state.stage===3;
    }
    $("undo").disabled = $("clear").disabled = !draft.order || state.stage===3;
    $("receipts").textContent = valid ? effects.join("　") || "尚未观察到回执" : "单个队列不能超过 6 张卡。";
    $("receipts").className = valid?"history":"history bad";
    $("verify").disabled = state.stage===3 || !valid || trace.length!==18 || !draft.source || !draft.run || !draft.slot;
    $("beats").textContent = `${trace.length} / 18`;
    save();
}
function reelDesk() {
    const r = state.reel, locked = state.stage===3;
    const entries = Object.values(r.lanes).flat();
    const ids = op => entries.filter(c=>c.op===op).map(c=>c.id);
    const lanes = r.lanes.X.map((_,i)=>`<tr><td class="v">${i+1}</td>${Object.values(r.lanes).map(lane=>{
        const c = lane[i];
        return `<td id="${c.id}"><em>${c.id}</em> <b>${c.move}</b> ${c.op}</td>`;
    }).join("")}</tr>`).join("");
    $("board").innerHTML = `<div class="result">${locked?"双关完成":"档案已修复"} <code>${state.restore_flag}</code>
    ${locked?`<code>${state.verify_flag}</code>`:""}</div>
    <div class="grid reel">
      <section>
        <div class="panel">
          <div class="panelhead"><h2>三轨队列</h2><span class="tag">起点 ${r.start}　/　FIFO</span></div>
          <p class="hint">共用游标和离开计数，冷启动。每拍先移动再操作落点。IN 写外来标记，SYS 写本地标记，SIM 只预演，RUN 落印并清空，CLR 清空。</p>
          <table id="lanes"><thead><tr><th>#</th><th>X</th><th>Y</th><th>Z</th></tr></thead><tbody>${lanes}</tbody></table>
          <div class="scratch">
            <div class="row"><h3>手动重放</h3><span class="tag" id="beats"></span></div>
            <div class="actions"><button id="addX">+ X</button><button id="addY">+ Y</button><button id="addZ">+ Z</button>
            <button id="undo">撤销</button><button id="clear">清空</button></div>
            <input id="order" aria-label="队列顺序" spellcheck="false" autocomplete="off" placeholder="输入 18 位 XYZ 序列" ${locked?"disabled":""}>
            <span class="muted">当前草稿的回执</span><div id="receipts"></div>
          </div>
          <div id="proof" class="controls">
            <label>写入 ${select("source",ids("IN"),draft.source,locked)}</label>
            <label>落印 ${select("run",ids("RUN"),draft.run,locked)}</label>
            <label>槽 ${select("slot",state.archive.records.map(o=>o.id),draft.slot,locked)}</label>
            <button id="verify" class="go">${locked?"已核验":"核验回执 →"}</button>
          </div>
        </div>
        <details><summary>查阅已恢复的对象档案</summary>${objects(true)}</details>
      </section>
      <section class="panel">
        <div class="panelhead"><h2>现场记录</h2><span class="tag">证据 / 草稿</span></div>
        <p class="hint">音是落点音色，占是操作前该槽是否非空，存是操作后全局非空槽数。点号表示没有记录。每列左侧为证据，右侧为你的回放。</p>
        <table id="tape"><thead><tr><th>拍</th><th>卡 @槽</th><th>音</th><th>占</th><th>存</th></tr></thead><tbody id="tapeRows"></tbody></table>
      </section>
    </div>
    <details><summary>推理提示 · 如何排除假回执？</summary><p>每三拍对照一次非空槽总数。覆盖不会增加总数，预演不会减少总数。冲突时回到最近一次分叉。判断来源时追溯同一槽上最后一次写入。</p></details>`;
    function setOrder(s) {
        draft.order = s.toUpperCase().replace(/[^XYZ]/g,"").slice(0,18);
        if ($("order").value !== draft.order) $("order").value = draft.order;
        preview();
    }
    $("order").oninput = e=>setOrder(e.target.value);
    for (const name of "XYZ") $("add"+name).onclick = ()=>setOrder(draft.order+name);
    $("undo").onclick = ()=>setOrder(draft.order.slice(0,-1));
    $("clear").onclick = ()=>setOrder("");
    for (const k of ["source","run","slot"]) $(k).onchange = e=>{draft[k]=e.target.value;preview();};
    $("verify").onclick = ()=>{
        const {order, source, run, slot} = draft;
        openCase("verify",{case:state.case, order, source, run, slot});
    };
    setOrder(draft.order);
}
async function boot() {
    try {
        rules = (await request("")).rules;
        $("rules").innerHTML = ["archive","reel"].map((k,i)=>
            `<h3>${i?"02　迟到的回执":"01　失真的快照"}</h3>`+rules[k].map(s=>`<p>${s}</p>`).join("")).join("");
        $("help").onclick = ()=>$("manual").showModal();
        $("tab1").onclick = ()=>{if (state && !busy) show(1);};
        $("tab2").onclick = ()=>{if (state?.reel && !busy) show(2);};
        $("new").onclick = ()=>{
            if (!state) openCase("new",{});
            else { $("reset").returnValue=""; $("reset").showModal(); }
        };
        $("reset").onclose = ()=>{if ($("reset").returnValue==="yes") openCase("new",{});};
        const prior = readDraft();
        if (prior.case) await openCase("resume",{case:prior.case},prior);
        else await openCase("new",{});
    } catch(e) { note("载入失败，请刷新页面。"+e.message); }
}
boot();
