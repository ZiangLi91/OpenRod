"use strict";
const $ = id => document.getElementById(id);
const metrics = [
  ["mass_g", "质量", "g", 2], ["cg_mm", "重心距竿底", "mm", 1],
  ["frequency_hz", "一阶频率", "Hz", 2], ["compliance_mm_N", "竿尖柔度", "mm/N", 1]
];
const searchLabels = {
  "design.plies.2.material":"第 3 层材料",
  "design.plies.2.span_mm.1":"第 3 层终点 mm",
  "design.mandrel_mm.0":"芯模根径 mm",
  "design.plies.3.angle_deg":"第 4 层纤维角 °",
  "design.plies.4.angle_deg":"第 5 层纤维角 °",
  "design.parts.1.positions_mm.0":"第 2 组首个配件位置 mm"
};
let current, defaults, baseline, version = 0, request = 0, running = false;
const baselines = new Map();
const drafts = new Map();
const pages = ["design", "casting", "search", "export-files"];
const storageKey = "openrod.workbench.drafts.v1";
let activePage, needsStatic = false, sweepResult, sweepPage = 0, showAll = false;
let startMode = "lure";
try {
  const saved = JSON.parse(sessionStorage.getItem(storageKey));
  for (const [mode,c] of Object.entries(saved?.drafts || {}))
    if (["lure","fixed"].includes(mode) && c.motion?.mode === mode) drafts.set(mode,c);
  if (["lure","fixed"].includes(saved?.mode)) startMode = saved.mode;
} catch { /* Browsers may disable session storage. In-memory drafts still work. */ }

function el(type, text, cls) {
  const node = document.createElement(type);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function button(text, handler, title) {
  const node = el("button", text);
  node.type = "button";
  if (title) node.setAttribute("aria-label", title);
  node.onclick = handler;
  return node;
}
function status(text, kind = "ready") {
  $("status").textContent = text;
  $("status").dataset.kind = kind;
}
function remember() {
  if (!current) return;
  drafts.set(current.motion.mode, current);
  try {
    sessionStorage.setItem(storageKey, JSON.stringify({mode:current.motion.mode, drafts:Object.fromEntries(drafts)}));
  } catch { /* JSON export is always available. */ }
}
function updateProject() {
  if (!current) return;
  const d = current.design;
  const modeName = current.motion.mode === "lure" ? "路亚竿" : "台钓竿";
  $("project-name").textContent = modeName;
  const originalRoot = defaults.case.design.mandrel_mm[0];
  $("design-example").textContent = `试一下：把模板的芯模根径从 ${originalRoot} 改到 ${originalRoot + .5} mm，再点「计算竿体」。`;
  const changed = JSON.stringify(current) !== JSON.stringify(defaults.case);
  $("design-state").textContent = changed ? "当前草稿" : "原始模板";
  $("project-meta").textContent = [
    Number.isFinite(d.length_mm) ? (d.length_mm / 1000).toFixed(2) + " m" : "竿长待填",
    d.plies.length + " 层铺层",
    d.parts.reduce((n,p)=>n+p.positions_mm.length,0) + " 个配件站位"
  ].join(" · ");
}
function clearAnalysis() {
  for (const id of ["castout", "castplot", "searchout", "cutout"]) $(id).replaceChildren();
  $("castempty").hidden = false;
  $("searchempty").hidden = false;
  $("cut-note").textContent = "点击「更新预览」，查看当前设计的裁片尺寸。";
  sweepResult = undefined;
}
function edited(scope = "design") {
  ++version;
  remember();
  updateProject();
  if (scope === "motion") {
    for (const id of ["castout","castplot"]) $(id).replaceChildren();
    $("castempty").hidden = false;
    status("抛投设置已更改。点击「运行抛投」计算。","stale");
    return;
  }
  needsStatic = true;
  clearAnalysis();
  for (const id of ["metrics","flexplot","layoutplot"]) $(id).dataset.stale = "true";
  updatePageStatus();
}
function updatePageStatus() {
  if (!current || running) return;
  if (activePage === "design") {
    status(needsStatic ? "设计已改，图表仍是上次结果。点击「计算竿体」更新。" : "竿体结果与当前设计一致。", needsStatic ? "stale" : "ready");
  } else if (activePage === "casting") {
    status($("castempty").hidden ? "已显示当前设计的抛投结果。" : "抛投使用当前设计，不用先回去点「计算竿体」。");
  } else if (activePage === "search") {
    status(!sweepResult ? "用当前设计做底稿。先选目标，再点击「开始搜索」。":"已显示当前筛选结果。");
  } else {
    status("导出使用当前设计，不用先回去点「计算竿体」。");
  }
}
function showPage(page, focus = true) {
  activePage = pages.includes(page) ? page : "design";
  for (const id of pages) $(id).hidden = id !== activePage;
  for (const a of document.querySelectorAll("[data-page]")) {
    if (a.dataset.page === activePage) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  if (focus) {
    $(activePage).querySelector("h1").focus({preventScroll:true});
    window.scrollTo(0,0);
  }
  updatePageStatus();
}
function go(page) {
  if (location.hash !== "#" + page) history.pushState(null,"","#" + page);
  showPage(page);
}
function historyPage() {
  const page = location.hash.slice(1);
  if (page !== activePage) showPage(page);
}
document.addEventListener("click", event => {
  const a = event.target.closest("a[href^='#']");
  if (!a || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  const page = a.getAttribute("href").slice(1);
  if (pages.includes(page)) {
    event.preventDefault();
    go(page);
  } else if (page === "active-page") {
    event.preventDefault();
    $("active-page").focus();
  }
});
window.addEventListener("popstate",historyPage);
window.addEventListener("hashchange",historyPage);
function option(key, label) {
  const o = el("option", label);
  o.value = key;
  return o;
}
function field(container, title, value, update, opt = {}) {
  const label = el("label", title);
  const input = el(opt.choices ? "select" : "input");
  if (opt.choices) {
    for (const [key, name] of opt.choices) input.append(option(key, name));
  } else {
    input.type = opt.text ? "text" : "number";
    if (!opt.text) input.step = "any";
  }
  if (opt.id) input.id = opt.id;
  input.value = value ?? "";
  input.addEventListener("input", () => {
    const parsed = opt.text || opt.choices ? input.value : (input.value === "" ? null : input.valueAsNumber);
    update(parsed);
    if (!opt.filter) edited(opt.scope);
    else {
      sweepResult = undefined;
      $("searchout").replaceChildren();
      $("searchempty").hidden = false;
      status("筛选条件已改，点击「开始搜索」更新。","stale");
    }
  });
  label.append(input);
  container.append(label);
  return input;
}
function grid(place, three = false) {
  const row = el("div", "", "fieldgrid" + (three ? " three" : ""));
  place.append(row);
  return row;
}
function panel(root, name, id, open) {
  const sect = el("details");
  sect.dataset.section = id;
  sect.open = open.has(id);
  sect.append(el("summary", name));
  root.append(sect);
  return sect;
}
function item(head, title) {
  const box = el("div", "", "rowbox"), row = el("div", "", "rowhead"), actions = el("span");
  row.append(el("b", title), actions);
  box.append(row);
  head.append(box);
  return [box, actions];
}
function redraw(change) {
  change();
  edited();
  editor();
}
function editor(fresh = false) {
  const root = $("inputs"), extra = $("design-details"), d = current.design, c = current.catalog;
  const open = fresh ? new Set() :
    new Set(Array.from(extra.querySelectorAll("details[open]"), x => x.dataset.section));
  root.replaceChildren();
  extra.replaceChildren();
  root.append(el("p","芯模是卷碳布的那根模具。先定竿长和两头直径。","helper"));
  const geom = grid(root);
  field(geom, "竿长 mm", d.length_mm, v => d.length_mm = v, {id:"rod-length"});
  for (const [i, title, id] of [[0, "芯模根径 mm", "mandrel-root"], [1, "芯模梢径 mm", "mandrel-tip"]])
    field(geom, title, d.mandrel_mm[i], v => d.mandrel_mm[i] = v, {id});
  field(geom, "握持点距竿底 mm", current.balance_pivot_mm, v => current.balance_pivot_mm = v);
  const plypane = panel(extra, `碳布铺层（${d.plies.length} 层）`, "plies", open);
  plypane.append(el("p","从内到外排列。纤维角 0° 表示顺着竿长，90° 表示绕竿一圈。","helper"));
  const materialChoices = Object.entries(c.materials).map(([k,m]) => [k, (m.supplier || k) + " · " + m.sku]);
  d.plies.forEach((p, i) => {
    const [box, act] = item(plypane, `第 ${i + 1} 层 · ${p.role || "未命名"}`);
    const shift = k => redraw(() => { [d.plies[i], d.plies[i+k]] = [d.plies[i+k], d.plies[i]]; });
    if (i > 0) act.append(button("↑", () => shift(-1), `第 ${i+1} 层向内移`));
    if (i < d.plies.length-1) act.append(button("↓", () => shift(1), `第 ${i+1} 层向外移`));
    if (d.plies.length > 1) act.append(button("删", () => redraw(() => d.plies.splice(i,1)), `删除第 ${i+1} 层`));
    const short = grid(box);
    field(short,"层名",p.role,v=>p.role=v,{text:true});
    field(short,"材料",p.material,v=>p.material=v,{choices:materialChoices});
    const long = grid(box,true);
    const plyFields = [
      ["起点 mm", p.span_mm, 0], ["终点 mm", p.span_mm, 1], ["纤维角 °", p, "angle_deg"],
      ["接缝角 °", p, "seam_deg"], ["搭接 mm", p, "lap_mm"]
    ];
    for (const [label, obj, key] of plyFields) field(long,label,obj[key],v=>obj[key]=v);
  });
  if (d.plies.length < 16) plypane.append(button("新增外层", () => redraw(() => {
    d.plies.push({...structuredClone(d.plies.at(-1)), role:"新外层"});
  })));
  const partpane = panel(extra, "导环、轮座及其他配件", "parts", open);
  partpane.append(el("p","所有安装位置都从竿底量起。","helper"));
  const partChoices = Object.entries(c.parts).map(([k,m]) => [k,[m.brand,m.model,m.size].join(" ")]);
  d.parts.forEach((p, i) => {
    const [box, act] = item(partpane, `配件组 ${i+1}`);
    act.append(button("删", () => redraw(() => d.parts.splice(i,1)), `删除配件组 ${i+1}`));
    field(box,"配件型号",p.id,v=>p.id=v,{choices:partChoices});
    const list = grid(box);
    p.positions_mm.forEach((x, j) => {
      field(list,`第 ${j+1} 个距竿底 mm`,x,v=>p.positions_mm[j]=v,{id:`part-${i}-${j}`});
    });
    if (p.positions_mm.length < 40) box.append(button("添加站位", () => redraw(() => p.positions_mm.push(d.length_mm))));
    if (p.positions_mm.length) box.append(button("删除末站", () => redraw(() => p.positions_mm.pop())));
  });
  if (partChoices.length && d.parts.length < 16)
    partpane.append(button("添加配件组",()=>redraw(()=>d.parts.push({id:partChoices[0][0],positions_mm:[0]}))));
  const dataset = panel(extra,"目录材料 / 配件质量","catalog",open);
  for(const [key,m] of Object.entries(c.materials)) {
    const [box] = item(dataset,[m.supplier,m.sku].join(" · "));
    box.append(el("p",m.elastic.basis,"helper"));
    const fields = grid(box,true);
    field(fields,"固化厚度 mm",m.cured_mm,v=>m.cured_mm=v);
    for(const [k,label] of [["E1_GPa","纵向模量 GPa"],["E2_GPa","横向模量 GPa"],["G12_GPa","剪切模量 GPa"],["nu12","泊松比"],["density","密度 kg/m³"]])
      field(fields,label,m.elastic[k],v=>m.elastic[k]=v);
    field(box,"弹性参数来源",m.elastic.basis,v=>m.elastic.basis=v,{text:true,id:`material-${key}-basis`});
  }
  for(const [key,p] of Object.entries(c.parts)) {
    field(dataset,[p.brand,p.model,p.size,"质量 g"].join(" "),p.mass_g,v=>p.mass_g=v,{id:`mass-${key}`});
    dataset.append(el("p",p.mass_basis || "未提供质量依据","helper"));
  }
  const advanced = grid(panel(extra,"高级：网格与裁片边距","geometry",open));
  field(advanced, "分析网格间距 mm", current.mesh_mm, v => current.mesh_mm = v);
  field(advanced, "剪切修正系数", current.shear_factor, v => current.shear_factor = v);
  field(advanced, "卷材边距 mm", d.edge_mm, v => d.edge_mm = v);
  field(advanced, "裁片间距 mm", d.gap_mm, v => d.gap_mm = v);
  const motionRoot = $("motion-inputs");
  const advancedMotion = motionRoot.querySelector("details")?.open || false;
  motionRoot.replaceChildren();
  const motion = grid(motionRoot), p = current.motion;
  for (const [k,t] of [
    ["payload_g","饵 / 坠重 g"],["stroke_s","挥竿时间 s"],["stroke_deg","挥竿角度 °"],["drop_m","初始垂线 m"],
  ]) field(motion,t,p[k],v=>p[k]=v,{id:`motion-${k}`,scope:"motion"});
  const more = grid(panel(motionRoot,"高级：线、放线和时间步","motion",advancedMotion ? new Set(["motion"]) : new Set()));
  for (const [k,t] of [
    ["line_N_m","线等效刚度 N/m"],["dt_s","时间步长 s"],["end_s","计算时长 s"],
    ...(p.mode === "lure" ? [["spool_g","线杯等效质量 g"],["brake","线杯阻尼"],["release_s","放线时间 s"]] : [])
  ]) field(more,t,p[k],v=>p[k]=v,{id:`motion-${k}`,scope:"motion"});
}
let sweepFields, objective, bounds;
function searchEditor() {
  const pane = $("searchinputs");
  pane.replaceChildren();
  objective = field(pane,"我最在乎","mass_g",()=>{}, {choices:[
    ["mass_g","整支竿更轻"],["swing_kg_m2","挥起来更轻"],["cg_mm","重心更靠近手柄"]
  ],filter:true});
  pane.append(el("p","以下是必须满足的条件，留空表示不限。柔度越大，同样的力会把竿尖压得越弯。","helper"));
  const filters = grid(pane);
  bounds = [
    ["compliance_mm_N","竿尖柔度 mm/N"],["frequency_hz","一阶频率 Hz"],["mass_g","质量 g"]
  ].map(([k,label])=>[
    k,...[0,1].map(i=>field(filters,label+(i?"上限":"下限"),defaults.limits[k]?.[i],()=>{},{filter:true}))
  ]);
  const advanced=panel(pane,"高级：改参与比较的候选值","options",new Set());
  advanced.append(el("p","默认值已经可以直接跑。要替换候选值，用逗号分隔。","helper"));
  const params=grid(advanced);
  sweepFields=Object.entries(defaults.variables).map(([key, values])=>[
    key,field(params,searchLabels[key] || key,values.join(", "),()=>{},{text:true,filter:true})
  ]);
}
async function get(url, body, binary = false) {
  const result = await fetch(url, body === undefined ? undefined : {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)
  });
  if (!result.ok) {
    const data = await result.json().catch(()=>({}));
    throw new Error(data.error || `请求失败（${result.status}）`);
  }
  return binary ? result.blob() : result.json();
}
function lock(locked) {
  running = locked;
  $("inputs").inert = locked;
  $("design-details").inert = locked;
  $("searchinputs").inert = locked;
  $("motion-inputs").inert = locked;
  $("searchout").inert = locked;
  for (const id of ["calculate","cast","draft","sweep","lure","fixed","reset","import","export","export-page","preview"]) $(id).disabled=locked;
  $("calculate").textContent = locked ? "处理中…" : "计算竿体";
}
async function run(label, fn) {
  if (running) return;
  const id = ++request, v = version;
  lock(true);
  status(label);
  try {
    await fn(() => id === request && v === version);
  } catch (err) {
    if (id === request) status(err.message, "error");
  } finally {
    if (id === request) lock(false);
  }
}
const svgNS="http://www.w3.org/2000/svg";
function svgNode(root, name, attrs={}, content) {
  const n=document.createElementNS(svgNS,name);
  for(const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
  if(content!==undefined) n.textContent=content;
  root.append(n);
  return n;
}
function svg(host,height,label) {
  const n=svgNode($(host),"svg",{viewBox:`0 0 660 ${height}`,role:"img","aria-label":label});
  $(host).replaceChildren(n);
  return n;
}
function plot(host, series, xMax, yMax, xlabel, ylabel, down=false) {
  const n=svg(host,188,ylabel+" / "+xlabel);
  const W=577,H=118,left=60,top=20;
  const X=x=>left+W*x/xMax,Y=y=>top+H*(down?y/yMax:1-y/yMax);
  const f=x=>Number(x.toPrecision(3)).toString();
  for(let i=0;i<=4;i++){
    const r=i/4;
    svgNode(n,"path",{d:`M${left} ${Y(r*yMax)}h${W} M${X(r*xMax)} ${top}v${H}`,stroke:"#d3dfd7"});
    svgNode(n,"text",{x:left-7,y:Y(r*yMax)+4,"text-anchor":"end","font-size":11,fill:"#4f605a"},f(r*yMax));
    svgNode(n,"text",{x:X(r*xMax),y:top+H+16,"text-anchor":"middle","font-size":11,fill:"#4f605a"},Number((r*xMax).toFixed(3)).toLocaleString("zh-CN",{useGrouping:false}));
  }
  svgNode(n,"text",{x:left,y:13,"font-size":11,fill:"#4f605a"},ylabel);
  svgNode(n,"text",{x:left+W,y:177,"text-anchor":"end","font-size":11,fill:"#4f605a"},xlabel);
  for(const [points,color,dash] of series) svgNode(n,"polyline",{
    fill:"none",stroke:color,"stroke-width":2.4,"stroke-dasharray":dash || "",
    points:points.map(([x,y])=>[X(x),Y(y)].join(",")).join(" ")
  });
}
function layout(result) {
  const n=svg("layoutplot",60+result.cuts.length*18,"铺层与配件站位");
  const L=current.design.length_mm, x=v=>58+577*v/L;
  svgNode(n,"path",{d:"M58 23H635",stroke:"#81968b"});
  result.parts.forEach(p=>{
    const g=svgNode(n,"g");
    svgNode(g,"circle",{cx:x(p.x_mm),cy:23,r:4.2,fill:p.kind==="seat"?"#bb720e":"#08735c"});
    svgNode(g,"title",{},`${p.model} ${p.size} · ${p.x_mm} mm`);
  });
  result.cuts.forEach((p,i)=>{
    const y=37+i*18;
    svgNode(n,"text",{x:12,y:y+9,"font-size":11,fill:"#41564d"},`P${i+1}   ${p.angle_deg}°`);
    const rect=svgNode(n,"rect",{x:x(p.from_mm),y,width:x(p.to_mm)-x(p.from_mm),height:10,rx:2,fill:i%2?"#79ae98":"#298469"});
    svgNode(rect,"title",{},`${p.role} · ${p.from_mm}–${p.to_mm} mm`);
  });
  svgNode(n,"text",{x:635,y:52+18*result.cuts.length,"font-size":11,"text-anchor":"end",fill:"#41564d"},`${L} mm`);
}
function table(host, head, rows, best) {
  const wrapper=el("div","","tablewrap"), t=el("table"), th=el("thead"), body=el("tbody"), h=el("tr");
  for(const title of head) h.append(el("th",title));
  th.append(h);
  rows.forEach((cells,i)=>{
    const row=el("tr");
    if(i===best) row.dataset.best=true;
    cells.forEach(v=>row.append(el("td",v)));
    body.append(row);
  });
  t.append(th,body); wrapper.append(t); host.append(wrapper);
}
function metric(label,value,unit,compare) {
  const box=el("div",label,"metric");
  box.append(el("strong",value+" "+unit));
  if(compare!==undefined) box.append(el("small",compare));
  return box;
}
function showStatic(result) {
  needsStatic = false;
  for (const id of ["metrics","flexplot","layoutplot"]) delete $(id).dataset.stale;
  const b=baseline.metrics, m=result.metrics;
  $("metrics").replaceChildren(...metrics.map(([k,label,unit,dp])=>{
    const delta=+(m[k]-b[k]).toFixed(dp);
    const comparison = delta === 0 ? "与模板相同" : `较模板 ${delta>0?"+":""}${delta.toFixed(dp)} ${unit}`;
    const box = metric(label,m[k].toFixed(dp),unit,comparison);
    if (k === "compliance_mm_N") box.title = "同样的力，数字越大，竿尖弯得越多。";
    return box;
  }));
  const shape=r=>r.curve.map(([x,y])=>[x,y*.01]);
  plot("flexplot",[[shape(baseline),"#747d78","5 4"],[shape(result),"#08735c"]],Math.max(current.design.length_mm,baseline.curve.at(-1)[0]),Math.max(.001,b.compliance_mm_N,m.compliance_mm_N)*.0104,"距竿底 mm","位移 mm",true);
  layout(result);
  $("details").textContent=`绕握持点的挥动惯量 ${m.swing_kg_m2.toFixed(5)} kg·m²　｜　水平持竿重力矩 ${m.torque_Nm.toFixed(3)} N·m`;
  $("cut-note").textContent = "显示当前设计的裁片尺寸估算。";
  $("cutout").replaceChildren();
  table($("cutout"),["层","材料","纤维角","沿卷 mm","横跨卷 mm"],result.cuts.map(p=>[p.order,p.sku,p.angle_deg+"°",p.feed_mm.toFixed(1),p.width_mm.toFixed(1)]));
}
function showCast(result) {
  $("castempty").hidden = true;
  const cards=el("div","","castmini");
  cards.append(metric("最高理论饵速",result.peak_speed.toFixed(2),"m/s"),metric("峰值线张力",result.peak_tension.toFixed(2),"N"),metric("最大能量平衡误差",result.balance_error.toExponential(2),"J"));
  $("castout").replaceChildren(cards);
  const a=result.trace;
  plot("castplot",[[a.map(r=>[r[0],r[5]]),"#08735c"]],Math.max(.001,a.at(-1)[0]),Math.max(.001,result.peak_speed)*1.05,"时间 s","饵速 m/s");
  const old=$("castplot").firstChild;
  const tension=el("div");
  tension.className="figtitle";
  tension.append(el("h3","线张力随时间"));
  $("castout").append(old,tension);
  plot("castplot",[[a.map(r=>[r[0],r[6]]),"#895d10"]],Math.max(.001,a.at(-1)[0]),Math.max(.001,result.peak_tension)*1.05,"时间 s","张力 N");
}
function download(blob, name) {
  const a=el("a"); a.href=URL.createObjectURL(blob); a.download=name; a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
async function load(mode, imported, {reset = false, restore = true} = {}) {
  return run("正在载入设计并计算…",async live=>{
    const next=await get("/api/preset/"+mode);
    if (!baselines.has(mode)) baselines.set(mode,await get("/api/static",{case:next.case}));
    const saved = reset ? undefined : drafts.get(mode);
    const c=imported || saved || next.case;
    let solved, problem;
    try { solved = await get("/api/static",{case:c}); }
    catch (err) {
      if (imported || !saved || !restore) throw err;
      problem = err.message;
    }
    if (!live()) return;
    current = structuredClone(c);
    defaults = next;
    baseline = baselines.get(mode);
    for (const k of ["lure","fixed"]) $(k).setAttribute("aria-pressed",String(k===mode));
    clearAnalysis();
    remember(); updateProject(); editor(true); searchEditor();
    if (solved) {
      showStatic(solved);
      status(imported ? "已导入并重新计算。" : saved ? "已恢复这支竿的草稿。" : "模板已计算，先改一个参数试试看。");
    } else {
      needsStatic = true;
      for (const id of ["flexplot","layoutplot","details"]) $(id).replaceChildren();
      $("metrics").replaceChildren(el("p","草稿还不能计算。请检查输入。","helper"));
      status("草稿已恢复。"+problem,"error");
    }
  });
}
function calculate(fromPreview = false) {
  if (!current) return;
  return run(fromPreview ? "正在生成裁片预览…" : "正在重新计算竿体…",async live=>{
    const result=await get("/api/static",{case:current});
    if (live()) {
      showStatic(result);
      status(fromPreview ? "裁片预览已更新。" : "竿体已重新计算。绿色为当前参数，虚线为模板。");
      if (!fromPreview && activePage === "design" && window.matchMedia("(max-width:820px)").matches)
        $("metrics").scrollIntoView({block:"center"});
    }
  });
}
function buildSearch() {
  const body={case:current,variables:{},limits:{},minimize:objective.value};
  for(const [k,input] of sweepFields){
    const tokens=input.value.split(/[,，]/).map(x=>x.trim()).filter(Boolean);
    const values=k.endsWith(".material")?tokens:tokens.map(Number);
    if (!values.length || values.some(v=>typeof v==="number"&&!Number.isFinite(v))) throw new Error("候选值用逗号分隔，数值栏只填数字。");
    body.variables[k]=values;
  }
  for(const [k,l,h] of bounds) {
    if(l.value!=="" || h.value!=="") body.limits[k]=[l.value===""?-1e10:Number(l.value),h.value===""?1e10:Number(h.value)];
  }
  return body;
}
function applyChanges(changes) {
  const candidate=structuredClone(current);
  for(const [path,value] of Object.entries(changes)) {
    const bits=path.split("."), leaf=bits.pop();
    bits.reduce((obj,key)=>obj[key],candidate)[leaf]=value;
  }
  return run("正在应用候选方案…",async live=>{
    const result=await get("/api/static",{case:candidate});
    if(!live()) return;
    current=candidate;
    edited();editor();showStatic(result);go("design");
    status("已应用并重新计算推荐方案。");
  });
}
function sweepRows() {
  const result = sweepResult, host = $("sweep-table");
  if (!result || !host) return;
  const eligible = result.rows.filter(row=>row.feasible);
  const rows = showAll ? result.rows : eligible;
  const size = 10, count = Math.max(1,Math.ceil(rows.length / size));
  sweepPage = Math.max(0,Math.min(sweepPage,count-1));
  const subset = rows.slice(sweepPage*size,(sweepPage+1)*size);
  host.replaceChildren();
  if (!subset.length) {
    host.append(el("p","没有方案同时满足所有约束。可以放宽柔度范围，或查看全部组合。","helper"));
    return;
  }
  table(host,["编号","质量 g","频率 Hz","柔度 mm/N","状态"],subset.map(r=>[
    r.id,r.metrics?.mass_g.toFixed(2)??"—",r.metrics?.frequency_hz.toFixed(2)??"—",
    r.metrics?.compliance_mm_N.toFixed(1)??"—",r.id===result.best?.id?"推荐":r.error??(r.feasible?"满足":"超出约束")
  ]),subset.findIndex(r=>r.id===result.best?.id));
  if (count > 1) {
    const pager = el("nav","","pager");
    pager.setAttribute("aria-label","候选列表分页");
    const prev=button("上一页",()=>advance(-1,"prev")), next=button("下一页",()=>advance(1,"next"));
    prev.id="sweep-prev"; next.id="sweep-next";
    prev.disabled=sweepPage===0; next.disabled=sweepPage+1===count;
    const pageInfo=el("span",`第 ${sweepPage+1} / ${count} 页`);
    pageInfo.setAttribute("aria-live","polite");
    pager.append(prev,pageInfo,next); host.append(pager);
    function advance(direction,focus) {
      sweepPage+=direction;
      sweepRows();
      const same=$("sweep-"+focus), other=$("sweep-"+(focus==="next"?"prev":"next"));
      (same && !same.disabled ? same : other)?.focus();
    }
  }
}
function showSweep(result) {
  const host=$("searchout"), eligible=result.rows.filter(r=>r.feasible).length;
  sweepResult = result; sweepPage = 0; showAll = false;
  $("searchempty").hidden = true;
  host.replaceChildren(el("p",`已计算 ${result.rows.length} 组，${eligible} 组满足约束。`,"helper"));
  if (result.best) {
    const rec=el("div","","recommendation");
    rec.append(el("h3",`推荐方案 #${result.best.id}`));
    const m=result.best.metrics;
    rec.append(el("p",`${m.mass_g.toFixed(2)} g · ${m.frequency_hz.toFixed(2)} Hz · 柔度 ${m.compliance_mm_N.toFixed(1)} mm/N`));
    const choiceText=Object.entries(result.best.changes)
      .filter(([path,v])=>path.split(".").reduce((obj,k)=>obj[k],current)!==v)
      .map(([path,v])=>`${searchLabels[path] || path}：${v}`);
    rec.append(el("p",choiceText.length ? choiceText.join("；") : "与当前设计参数相同。"));
    rec.append(button("应用推荐方案",()=>applyChanges(result.best.changes)));
    host.append(rec);
  }
  const label=el("label","","checkline"), checkbox=el("input");
  checkbox.type="checkbox";
  label.append(checkbox,document.createTextNode("显示全部组合（含未达标）"));
  checkbox.onchange=()=>{ showAll=checkbox.checked; sweepPage=0; sweepRows(); };
  const resultsTable=el("div");
  resultsTable.id="sweep-table";
  host.append(label,resultsTable);
  sweepRows();
}
for (const mode of ["lure","fixed"]) $(mode).onclick=()=>{
  if(current?.motion.mode !== mode) load(mode);
};
$("reset").onclick=()=>{
  if (current && JSON.stringify(current) !== JSON.stringify(defaults.case) &&
      !window.confirm("恢复这支竿的模板？当前参数会丢失，另一种竿型的草稿不受影响。")) return;
  load(current?.motion.mode || "lure",undefined,{reset:true});
};
$("calculate").onclick=()=>calculate();
$("preview").onclick=()=>calculate(true);
$("cast").onclick=()=>current&&run("正在积分抛投过程…",async live=>{
  const result=await get("/api/cast",{case:current});
  if(live()){showCast(result);status("抛投计算完成。结果未进行实物校准。");}
});
$("sweep").onclick=()=>current&&run("正在枚举并筛选候选设计…",async live=>{
  const result=await get("/api/sweep",buildSearch());
  if(live()){showSweep(result);status("候选组合计算完成。");}
});
$("draft").onclick=()=>current&&run("正在生成制造草稿…",async live=>{
  const blob=await get("/api/draft",{case:current},true);
  if(live()){download(blob,"OpenRod-manufacturing-draft.zip");status("制造草稿已生成。");}
});
$("export").onclick=$("export-page").onclick=()=>{
  if(!current)return;
  download(new Blob([JSON.stringify({case:current,variables:{},limits:{},minimize:"mass_g"},null,2)],{type:"application/json"}),"OpenRod-design.json");
  status("已发起设计 JSON 下载。");
};
$("import").onclick=()=>$("file").click();
$("file").onchange=async ()=>{
  const f=$("file").files[0]; $("file").value="";
  if(!f)return;
  try{
    if(f.size>262144)throw new Error("JSON 文件大于 256 KB。");
    const data=JSON.parse(await f.text()), next=data.case||data;
    if(!["lure","fixed"].includes(next.motion?.mode))throw new Error("JSON 里缺少有效的抛投模式。");
    await load(next.motion.mode,next);
  }catch(e){status(e.message,"error");}
};
showPage(location.hash.slice(1),false);
load(startMode);
