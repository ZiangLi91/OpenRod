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
const searches = new Map();
const indicators = [...metrics,
  ["swing_kg_m2","握点转动惯量","kg·m²",6], ["torque_Nm","水平静力矩","N·m",4]
];
const indicator = key => indicators.find(([k]) => k === key);
const goals = [["mass_g","整支竿更轻"],["swing_kg_m2","握点转动惯量更小"],["cg_mm","重心更靠近竿底"]];
const limitEdge = 1e10;
const pages = ["design", "search", "export-files", "appearance"];
const subpages = {casting:"search", "inverse-area":"search"};
const storageKey = "openrod.workbench.drafts.v1";
let activePage, needsStatic = false, sweepResult, sweepPage = 0, showAll = false;
let startMode = "lure";
try {
  const saved = JSON.parse(sessionStorage.getItem(storageKey));
  for (const [mode,c] of Object.entries(saved?.drafts || {}))
    if (["lure","fixed"].includes(mode) && c.motion?.mode === mode) drafts.set(mode,c);
  for (const mode of drafts.keys()) {
    if (saved.searches?.[mode]) searches.set(mode,saved.searches[mode]);
  }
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
    sessionStorage.setItem(storageKey, JSON.stringify({mode:current.motion.mode, drafts:Object.fromEntries(drafts), searches:Object.fromEntries(searches)}));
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
  resetCast();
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
    resetCast();
    for (const id of ["castout","castplot"]) $(id).replaceChildren();
    $("castempty").hidden = false;
    status("抛投设置已更改。点击「运行抛投」计算。","stale");
    return;
  }
  drawFinish();
  clearBend();
  inverseEditor();
  $("seatFit").replaceChildren();
  needsStatic = true;
  clearAnalysis();
  for (const id of ["metrics","blankStats","eiplot","flexplot","layoutplot"]) $(id).dataset.stale = "true";
  updatePageStatus();
}
function updatePageStatus() {
  if (!current || running) return;
  if (activePage === "design") {
    status(needsStatic ? "设计已改，图表仍是上次结果。点击「计算竿体」更新。" : "竿体结果与当前设计一致。", needsStatic ? "stale" : "ready");
  } else if (activePage === "search") {
    status((!sweepResult ? "用当前设计做底稿。先选目标，再点击「开始搜索」。":"已显示当前筛选结果。")+
      ($("castempty").hidden ? "　下方已有当前设计的抛投结果。" : "　试抛直接用当前设计，不用先回去点「计算竿体」。"));
  } else if (activePage === "appearance") {
    status("外观搭配只看样子，不改竿体参数，也不影响计算结果。");
  } else {
    status("导出使用当前设计，不用先回去点「计算竿体」。");
  }
}
function showPage(page, focus = true) {
  const anchor = subpages[page];
  if (anchor) page = anchor;
  if (page!=="search") pauseCast();
  activePage = pages.includes(page) ? page : "design";
  for (const id of pages) $(id).hidden = id !== activePage;
  for (const a of document.querySelectorAll("[data-page]")) {
    if (a.dataset.page === activePage) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  if (anchor) {
    const target = $(Object.keys(subpages).find(k => subpages[k] === page && location.hash === "#"+k) || "casting");
    requestAnimationFrame(() => target.scrollIntoView({block:"start"}));
  } else if (focus) {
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
      searches.set(current.motion.mode, readFilters());
      remember();
      updateCount();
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
  loadFinish();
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
    field(short,"材料",p.material,v=>p.material=v,{choices:materialChoices,id:"ply-material-"+i});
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
    field(box,"配件型号",p.id,v=>p.id=v,{choices:partChoices,id:"part-model-"+i});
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
  dataset.append(el("p","从相近型号复制后，按自己的规格书核对参数和来源。复制件保留原数值，选择到铺层或配件组后才参与计算。","helper"));
  function duplicate(collection, key, material) {
    let i=1;
    const prefix=material?"cloth":"part";
    while(Object.hasOwn(collection,prefix+i)) i++;
    const id=prefix+i, copy=structuredClone(collection[key]);
    copy.source="待核实 · 复制自 "+key;
    if(material) {
      copy.supplier="自定义";
      copy.sku=id;
      copy.elastic.basis=copy.source;
    } else {
      copy.brand="自定义";
      copy.model=id;
      copy.mass_basis=copy.source;
      copy.review="请核对安装尺寸和质量";
      copy.extra_EI_Nm2=0;
      copy.EI_basis="";
    }
    redraw(()=>collection[id]=copy);
    $(id+"-identity").focus();
    $(id+"-identity").select();
  }
  function identity(box, key, record, material) {
    const keys=material?["supplier","sku"]:["brand","model","size"];
    const titles=material?["供应商","碳布型号"]:["品牌","型号","规格"];
    const fields=grid(box);
    const update=()=>{
      const name=keys.map(k=>record[k]).join(" · ");
      box.querySelector("b").textContent=key+" · "+name;
      const prefix=material?"ply-material-":"part-model-";
      for(const select of extra.querySelectorAll("select[id^='"+prefix+"']"))
        for(const option of select.options)
          if(option.value===key) option.textContent=name;
    };
    keys.forEach((k,i)=>field(fields,titles[i],record[k],v=>{ record[k]=v; update(); },
      {text:true,id:key+"-"+(i===0?"identity":k)}));
    field(box,"资料来源",record.source??c.parts_source,v=>record.source=v,{text:true,id:key+"-source"});
  }
  for(const [key,m] of Object.entries(c.materials)) {
    const [box,actions] = item(dataset,[key,m.supplier,m.sku].join(" · "));
    actions.append(button("复制新增",()=>duplicate(c.materials,key,true),"复制碳布 "+key));
    identity(box,key,m,true);
    const fields = grid(box,true);
    for(const [k,label] of [["roll_mm","幅宽 mm"],["fibre_gsm","纤维 g/m²"],["resin_fraction","树脂质量比 0–1"],["cured_mm","固化厚度 mm"]])
      field(fields,label,m[k],v=>m[k]=v,{id:key+"-"+k});
    for(const [k,label] of [["E1_GPa","纵向模量 GPa"],["E2_GPa","横向模量 GPa"],["G12_GPa","剪切模量 GPa"],["nu12","泊松比"],["density","密度 kg/m³"]])
      field(fields,label,m.elastic[k],v=>m.elastic[k]=v);
    field(box,"弹性参数来源",m.elastic.basis,v=>m.elastic.basis=v,{text:true,id:`material-${key}-basis`});
  }
  dataset.append(el("p","每个型号的加固区间从安装站位向两侧量取。仅填已知的等效附加弯曲刚度，默认 0。重叠区间累加。","helper"));
  for(const [key,p] of Object.entries(c.parts)) {
    const [box,actions]=item(dataset,[key,p.brand,p.model,p.size].join(" · "));
    actions.append(button("复制新增",()=>duplicate(c.parts,key,false),"复制配件 "+key));
    identity(box,key,p,false);
    const dims=grid(box);
    const seatFields=grid(box);
    seatFields.hidden=p.kind!=="seat";
    field(seatFields,"轮座全长 mm",p.seat_length_mm??100,v=>p.seat_length_mm=v,{id:key+"-length"});
    field(seatFields,"轮座外径 mm",p.seat_od_mm??20,v=>p.seat_od_mm=v,{id:key+"-od"});
    const ringFields=grid(box);
    const ringKinds=["guide","tip"];
    ringFields.hidden=!ringKinds.includes(p.kind);
    field(dims,"类别",p.kind,v=>{p.kind=v;seatFields.hidden=v!=="seat";ringFields.hidden=!ringKinds.includes(v);},{choices:[["seat","轮座"],["guide","导环"],["tip","顶环"],["other","其他"]],id:key+"-kind"});
    field(dims,"安装孔径 mm（可空）",p.bore_mm,v=>p.bore_mm=v,{id:key+"-bore"});
    field(dims,"安装质量 g",p.mass_g,v=>p.mass_g=v,{id:`mass-${key}`});
    field(seatFields,"渔轮出线高度 mm（可空；填 0 表示从轮座处竿轴出线）",p.reel_height_mm,v=>p.reel_height_mm=v,{id:key+"-reel-height"});
    field(ringFields,"导环中心高度 mm（可空）",p.ring_height_mm,v=>p.ring_height_mm=v,{id:key+"-ring-height"});
    field(box,"质量依据",p.mass_basis,v=>p.mass_basis=v,{text:true,id:key+"-mass-basis"});
    field(box,"装配备注",p.review,v=>p.review=v,{text:true});
    const spans = grid(box,true);
    for(const [k,title] of [["toward_butt_mm","向竿底延伸 mm"],["toward_tip_mm","向竿尖延伸 mm"],["extra_EI_Nm2","附加 EI N·m²"]])
      field(spans,title,p[k]??0,v=>p[k]=v,{id:key+"-"+k});
    field(box,"附加 EI 依据",p.EI_basis??"",v=>p.EI_basis=v,{text:true,id:key+"-basis"});
  }
  const advanced = grid(panel(extra,"高级：网格与裁片边距","geometry",open));
  field(advanced, "分析网格间距 mm", current.mesh_mm, v => current.mesh_mm = v);
  field(advanced, "剪切修正系数", current.shear_factor, v => current.shear_factor = v);
  field(advanced, "卷材边距 mm", d.edge_mm, v => d.edge_mm = v);
  field(advanced, "裁片间距 mm", d.gap_mm, v => d.gap_mm = v);
  field(advanced, "量产排版：一次排几支", d.copies ?? 1, v => d.copies = Math.max(1, Math.min(50, Math.round(v))), {id:"copies"});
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
  field(more,"线拉伸刚度 EA N（可空，填了线随放线变软）",p.line_EA_N,v=>p.line_EA_N=v,{id:"motion-line_EA_N",scope:"motion"});
  field(more,"竿身一阶阻尼比（可空，如 0.01）",p.rod_damping_ratio,v=>p.rod_damping_ratio=v,{id:"motion-rod_damping_ratio",scope:"motion"});
  if (p.mode === "lure") field(more,"导环朝向",p.guide_side ?? "below",v=>p.guide_side=v,{choices:[["below","竿下方（纺车）"],["above","竿上方（枪柄）"]],id:"motion-guide_side",scope:"motion"});
  const posePanel=panel(motionRoot,"自定义挥竿动作","poses",p.poses ? new Set(["poses"]) : new Set());
  posePanel.append(el("p","每行依次为时间 s、竿底向右 mm、竿底向上 mm、从竖直顺时针转角 °。首行全为零，末帧后保持姿态。","helper"));
  const input=el("textarea");
  input.id="poseData";
  input.rows=6;
  input.maxLength=36000;
  input.setAttribute("aria-label","竿底动作关键帧");
  input.value=p.poses?.map(row=>row.join(",")).join("\n") ?? "";
  const note=el("p","","helper");
  function syncPose() {
    const custom=!!p.poses;
    for(const key of ["stroke_s","stroke_deg"]) $("motion-"+key).disabled=custom;
    note.textContent=custom ? "按关键帧驱动竿底，常规挥竿时间和角度已停用。" : "留空使用常规挥竿。示例为合成动作。";
  }
  input.oninput=()=>{
    if(!input.value.trim()) delete p.poses;
    else p.poses=input.value.trim().split(/\r?\n/).map(line=>
      line.split(/[,，\t]/).map(v=>v.trim() && Number.isFinite(Number(v)) ? Number(v) : v));
    syncPose();
    edited("motion");
  };
  posePanel.append(input,button("填入示例动作",()=>{
    input.value="0,0,0,0\n0.10,25,15,9\n0.20,95,25,32\n0.28,120,10,40";
    input.oninput();
  }),button("恢复常规挥竿",()=>{input.value="";input.oninput();}),note);
  syncPose();
}
let sweepFields, objective, bounds;
function readFilters() {
  return {
    minimize:objective.value,
    limits:Object.fromEntries(bounds.map(([k,l,h])=>[k,[l.value,h.value]])),
    variables:Object.fromEntries(sweepFields.map(([k,input])=>[k,input.value]))
  };
}
function filtersFor(job) {
  return {
    minimize: job.minimize,
    limits: Object.fromEntries(Object.entries(job.limits).map(([k,[l,h]])=>
      [k,[l===-limitEdge ? "" : String(l), h===limitEdge ? "" : String(h)]])),
    variables: Object.fromEntries(Object.entries(job.variables).map(([k,v])=>[k,v.join(", ")]))
  };
}
function tokens(input) {
  return input.value.split(/[,，]/).map(x=>x.trim()).filter(Boolean);
}
function updateCount() {
  const count=sweepFields.reduce((n,[,input])=>n*tokens(input).length,1);
  $("count").textContent=count>144 ? "超过 144 组，请减少候选值。" :
    count ? "将计算 "+count+" 组候选" : "请补齐候选值。";
}
function searchEditor() {
  const pane = $("searchinputs");
  pane.replaceChildren();
  const spec=searches.get(current.motion.mode) || filtersFor(defaults);
  objective = field(pane,"我最在乎",spec.minimize,()=>{}, {choices:goals,filter:true,id:"objective"});
  pane.append(el("p","同样的角加速度下，握点转动惯量越小，需要的惯性力矩越小。","helper"));
  pane.append(el("p","范围含两端，留空不限。柔度表示竿尖每受 1 N 横向力时的线性挠度。","helper"));
  const filters = grid(pane);
  bounds = [];
  const more = panel(pane,"更多约束 · 重心、惯量与力矩","limits",new Set());
  const extra=grid(more);
  for (const key of ["compliance_mm_N","frequency_hz","mass_g","cg_mm","swing_kg_m2","torque_Nm"]) {
    const [,label,unit]=indicator(key);
    const parent=bounds.length<3 ? filters : extra;
    const pair=spec.limits[key] || ["",""];
    if(parent===extra && pair.some(Boolean)) more.open=true;
    bounds.push([key,...pair.map((v,i)=>field(parent,label+" "+unit+(i?"上限":"下限"),
      v,()=>{},{filter:true,id:key+"-"+i}))]);
  }
  const advanced=panel(pane,"高级：改参与比较的候选值","options",new Set());
  advanced.append(el("p","用逗号分隔，每项最多 12 个值。删除铺层或配件后，请核对编号。","helper"));
  const params=grid(advanced);
  sweepFields=Object.entries(spec.variables).map(([key, values])=>[
    key,field(params,searchLabels[key] || key,values,()=>{},{text:true,filter:true})
  ]);
  const count=el("p","","helper");
  count.id="count"; count.setAttribute("aria-live","polite"); pane.append(count);
  updateCount();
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
  $("finish").inert = locked;
  $("inputs").inert = locked;
  $("design-details").inert = locked;
  $("searchinputs").inert = locked;
  $("motion-inputs").inert = locked;
  $("searchout").inert = locked;
  $("inverse-area").inert = locked;
  for (const id of ["bendtest","specimen","gravity","tipforce","calculate","cast","draft","sweep","inverse","inv-preview","inv-play-load","inv-play-angle","lure","fixed","reset","import","export","export-page","preview"]) $(id).disabled=locked;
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
    cells.forEach(v=>{
      const td=el("td");
      if (v instanceof Node) td.append(v);
      else td.textContent=v;
      row.append(td);
    });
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
let trial;
const readings = new Map();
function stationCurve(points) {
  let distance=0;
  return points.map(([x,y],i)=>{
    if(i) distance+=Math.hypot(x-points[i-1][0],y-points[i-1][1]);
    return [distance,x,y];
  });
}
function compareReadings() {
  $("residualTable").replaceChildren();
  $("residual").textContent="";
  const text=$("observations").value.trim();
  if (!trial || !text) return;
  const lines=text.split(/\r?\n/);
  if(lines.length>500) {
    $("residual").textContent="一次最多对比 500 个站位。";
    return;
  }
  const rows=[], curve=trial.full;
  let sum=0, peak=0;
  for(const [index,line] of lines.entries()) {
    const fields=line.split(/[,，\t]/).map(v=>v.trim());
    const [s,y]=fields.map(Number);
    if(fields.length!==2 || fields.some(v=>!v || !Number.isFinite(Number(v))) ||
       s<0 || s>trial.length || Math.abs(y)>trial.length) {
      $("residual").textContent="请检查第 "+(index+1)+" 行的数字、站位和单位。";
      return;
    }
    let lo=0, hi=curve.length-1;
    while(hi-lo>1) {
      const mid=(hi+lo)>>1;
      if(curve[mid][0]<s) lo=mid; else hi=mid;
    }
    const [a,,ya]=curve[lo], [b,,yb]=curve[hi];
    const predicted=ya+(yb-ya)*(s-a)/(b-a);
    const error=predicted-y;
    rows.push([s,y,predicted.toFixed(3),error.toFixed(3)]);
    sum+=error*error;
    peak=Math.max(peak,Math.abs(error));
  }
  $("residual").textContent=rows.length+" 点 · 均方根误差 "+Math.sqrt(sum/rows.length).toFixed(3)+" mm · 最大绝对误差 "+peak.toFixed(3)+" mm";
  table($("residualTable"),["站位 mm","实测 mm","预测 mm","预测 − 实测 mm"],rows);
}
$("observations").oninput=()=>{
  if (trial) readings.set(trial.key,$("observations").value);
  compareReadings();
};
$("bendcsv").onclick=()=>{
  if(!trial) return;
  const lines=["specimen,gravity,tip_force_N,station_mm,horizontal_mm,down_mm"];
  for(const [ratio,curve] of [[.5,trial.half],[1,trial.full]])
    for(const [s,x,y] of curve) lines.push([trial.specimen,trial.gravity,trial.force*ratio,s,x,y].join(","));
  download(new Blob([lines.join("\n")],{type:"text/csv"}),"OpenRod-"+trial.specimen+"-bend.csv");
};
$("specimen").onchange=clearBend;
function clearBend() {
  trial=null;
  $("measurements").hidden=true;
  $("observations").value="";
  compareReadings();
  $("bendplot").hidden = true;
  $("bendnote").textContent = "";
}
$("gravity").onchange = clearBend;
$("tipforce").oninput = clearBend;
$("bendtest").onclick = () => {
  if (needsStatic) return status("请先计算竿体。","stale");
  const force = $("tipforce").valueAsNumber;
  if (!Number.isFinite(force) || force < 0 || force > 50)
    return status("请输入 0 到 50 N 的载荷。","error");
  run("正在求解静载平衡…", async live => {
    const specimen=$("specimen").value, gravity=$("gravity").checked;
    const [half,full] = await get("/api/bend",{case:current,force,gravity,bare:specimen==="bare"});
    if (!live() || force !== $("tipforce").valueAsNumber) return;
    trial={specimen,gravity,force,length:current.design.length_mm,half:stationCurve(half),full:stationCurve(full)};
    trial.key = [current.motion.mode,trial.length,specimen,gravity,force].join("/");
    $("observations").value = readings.get(trial.key) || "";
    $("measurements").hidden=false;
    compareReadings();
    $("bendplot").hidden = false;
    plot("bendplot",[[half,"#747d78","5 4"],[full,"#08735c"]],
      current.design.length_mm, Math.max(1,full.at(-1)[1]*1.05),"水平距离 mm","下挠 mm",true);
    $("bendnote").textContent = (specimen==="bare" ? "裸胚 · " : "成品 · ") + ($("gravity").checked ? "含自重 · " : "") + [half,full].map((curve,i)=>
      (i ? "实线" : "虚线") + " " + force*(i+1)/2 + " N · 竿尖下挠 " +
      curve.at(-1)[1].toFixed(2) + " mm").join("　");
    status("静载试验完成。");
  });
};
function drawRolls({rolls,cuts}) {
  const host=$("cutout");
  host.replaceChildren();
  $("cut-note").textContent="卷长方向 → 与纤维平行。裁片按真实外形紧凑排版，可以掉头 180°（标 ↻），但不会翻面，纤维方向不变。按铺层编号选中裁片核对位置，坐标从卷材左下角量起。利用率按裁片面积除以整幅占用面积计算。量产时在「高级」里设一次排几支，支数越多越省料。";
  rolls.forEach((sheet,index)=>{
    const card=el("section","","rollcard");
    const m=current.catalog.materials[sheet.material];
    const w=sheet.length_mm, h=sheet.width_mm;
    const use=sheet.area_m2*1e8/(w*h), old=sheet.boxes_length_mm, n=sheet.copies||1;
    const saved=old>w+1e-6?`　比按包围框排版（${old.toFixed(0)} mm，利用率 ${(sheet.area_m2*1e8/(old*h)).toFixed(1)}%）省 ${(100*(1-w/old)).toFixed(1)}% 卷长`:"";
    card.append(el("h3",`卷 ${index+1} · ${m.supplier} · ${m.sku}${n>1?` · 一次排 ${n} 支`:""}`),
      el("p",`用长 ${w.toFixed(2)} mm × 幅宽 ${h} mm　利用率 ${use.toFixed(1)}%${n>1?`　每支约 ${(w/n).toFixed(0)} mm`:""}　裁片合计 ${sheet.prepreg_g.toFixed(2)} g${saved}`));
    const view=svgNode(card,"svg",{viewBox:`0 0 ${w} ${h}`,role:"img","aria-label":"卷 "+(index+1)+" 裁片排版"});
    svgNode(view,"rect",{width:w,height:h,fill:"#edf1ed"});
    const margin=current.design.edge_mm;
    for(const y of [margin,h-margin])
      svgNode(view,"path",{d:`M0 ${y}H${w}`,stroke:"#819286","stroke-dasharray":"4 4","vector-effect":"non-scaling-stroke"});
    const choices=el("div","","rollchoices"), detail=el("p","","rollinfo");
    card.append(choices,detail);
    const entries=[];
    function select(order, copy=1) {
      for(const [id,shape,control,c] of entries) {
        shape.setAttribute("fill",order!==id?"#bedbd1":c===copy?"#dba16a":"#ead0b4");
        control?.setAttribute("aria-pressed",String(order===id));
      }
      const p=cuts[order-1];
      const spot=sheet.pieces.find(q=>q.order===order && q.copy===copy);
      detail.textContent=`第 ${order} 层${n>1?` · 第 ${copy} 支`:""} · ${p.role} · ${p.shape==="sector"?"扇环":"矩形"}${spot.turned?" · 掉头 180°":""}　包围框左下角 (${spot.x_mm.toFixed(2)}, ${spot.y_mm.toFixed(2)}) mm　覆盖竿身 ${p.from_mm}–${p.to_mm} mm　搭接 ${p.lap_mm} mm　接缝 ${p.seam_deg}°　${p.prepreg_g.toFixed(2)} g`;
    }
    for(const {order,copy,points} of sheet.pieces) {
      const label="第 "+order+" 层 · "+cuts[order-1].angle_deg+"°"+(n>1?" · 第 "+copy+" 支":"");
      const shape=svgNode(view,"polygon",{points,stroke:"#18574d","vector-effect":"non-scaling-stroke"});
      svgNode(shape,"title",{},label);
      shape.onclick=()=>select(order,copy);
      let control=null;
      if(copy===1) {
        control=button("第 "+order+" 层 · "+cuts[order-1].angle_deg+"°",()=>select(order));
        choices.append(control);
      }
      entries.push([order,shape,control,copy]);
    }
    select(sheet.pieces[0].order);
    host.append(card);
  });
}

function showStatic(result) {
  drawFinish();
  clearBend();
  needsStatic = false;
  refreshBase();
  for (const id of ["metrics","blankStats","eiplot","flexplot","layoutplot"]) delete $(id).dataset.stale;
  const b=baseline.metrics, m=result.metrics;
  const steps=k=>result.stiffness.flatMap(row=>[[row[0],row[k]],[row[1],row[k]]]);
  plot("eiplot",[[steps(2),"#08735c"],[steps(3),"#9a5935","5 4"]],
       current.design.length_mm,Math.max(...result.stiffness.map(r=>r[2]))*1.05,
       "距竿底 mm","EI N·m²");
  $("blankStats").replaceChildren();
  table($("blankStats"),["指标","裸胚","成品","装配变化"],indicators.map(([k,label,unit,dp])=>
    [label+" "+unit,result.blank[k].toFixed(dp),m[k].toFixed(dp),(m[k]-result.blank[k]).toFixed(dp)]));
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
  $("seatFit").replaceChildren();
  for(const seat of result.parts.filter(p=>p.kind==="seat")) {
    const gap=seat.min_radial_gap_mm;
    $("seatFit").append(el("p",seat.model+" · 安装区间 "+seat.seat_start_mm+"–"+seat.seat_end_mm+
      " mm · 最大竿径 "+seat.max_blank_od_mm.toFixed(3)+" mm · "+
      (gap===""?"安装孔径未填": "最小径向间隙 "+gap.toFixed(3)+" mm")));
  }
  $("details").textContent=`绕握持点的挥动惯量 ${m.swing_kg_m2.toFixed(5)} kg·m²　｜　水平持竿重力矩 ${m.torque_Nm.toFixed(3)} N·m`;
  drawRolls(result);
  table($("cutout"),["层","材料","纤维角","沿卷 mm","横跨卷 mm"],result.cuts.map(p=>[p.order,p.sku,p.angle_deg+"°",p.feed_mm.toFixed(1),p.width_mm.toFixed(1)]));
}
let playbackID=null;
function pauseCast() {
  cancelAnimationFrame(playbackID);
  playbackID=null;
  $("playcast").textContent="播放";
}
function resetCast() {
  pauseCast();
  $("replay").hidden=true;
  $("castscene").replaceChildren();
  for(const id of ["driveCSV","peakForce","peakTorque","peakPower","peakV","peakT","peakK","playcast","playspeed","castframe"])
    $(id).onclick=$(id).oninput=null;
}
function replayCast({trace,rods,path,line_points,butt_deg,drive,frame_steps,drive_peaks}) {
  resetCast();
  $("replay").hidden=false;
  const scene=svg("castscene",350,"抛投回放，等比例平面坐标");
  let left=0,right=0,bottom=0,top=0;
  for(let i=0;i<trace.length;i++) {
    for(const [x,y] of [...rods[i],trace[i].slice(3,5)]) {
      left=Math.min(left,x); right=Math.max(right,x);
      bottom=Math.min(bottom,y); top=Math.max(top,y);
    }
  }
  const scale=Math.min(590/(right-left || 1),285/(top-bottom || 1));
  const X=x=>330+scale*(x-(right+left)/2);
  const Y=y=>172-scale*(y-(top+bottom)/2);
  const points=coords=>coords.map(([x,y])=>X(x)+","+Y(y)).join(" ");
  const line=(stroke,width)=>svgNode(scene,"polyline",{stroke,fill:"none","stroke-width":width,"stroke-linejoin":"round"});
  const dot=(r,fill)=>svgNode(scene,"circle",{r,fill});
  const set=(node,[x,y])=>{node.setAttribute("cx",X(x));node.setAttribute("cy",Y(y));};
  const bar=10**Math.floor(Math.log10(140/scale));
  svgNode(scene,"path",{d:"M24 323v5h"+scale*bar+"v-5",stroke:"#526058",fill:"none"});
  svgNode(scene,"text",{x:24,y:317,"font-size":13,fill:"#526058"},bar+" m");
  const track=line("#b56e40",1.8), rod=line("#08735c",4), cable=line("#366797",1.6);
  track.setAttribute("stroke-dasharray","2 4");
  const guides=path.map(()=>dot(3.3,"#193d42"));
  const handTrack=line("#76518b",2);
  const butt=dot(5,"#76518b");
  const lure=dot(5.5,"#d16c1d");
  const slider=$("castframe"), last=trace.length-1;
  slider.max=last;
  function draw(i) {
    slider.value=i;
    const row=trace[i], nodes=rods[i], payload=row.slice(3,5);
    rod.setAttribute("points",points(nodes));
    track.setAttribute("points",points(trace.slice(0,i+1).map(r=>r.slice(3,5))));
    const through=line_points?line_points[i]:path.map(j=>nodes[j]);
    cable.setAttribute("points",points([...through,payload]));
    cable.setAttribute("stroke-dasharray",row[6]>0?"none":"5 4");
    guides.forEach((node,k)=>set(node,through[k]));
    set(lure,payload);
    set(butt,nodes[0]);
    handTrack.setAttribute("points",points(rods.slice(0,i+1).map(r=>r[0])));
    const [,fx,fy,moment,power,work]=drive[frame_steps[i]];
    $("driveStats").textContent=[
      "水平 "+fx.toFixed(3)+" N","竖直 "+fy.toFixed(3)+" N",
      "合力 "+Math.hypot(fx,fy).toFixed(3)+" N","力矩 "+moment.toFixed(4)+" N·m",
      "功率 "+power.toFixed(3)+" W","净输入功 "+work.toFixed(4)+" J"
    ].join(" · ");
    $("framestats").textContent=[row[0].toFixed(5)+" s","饵速 "+row[5].toFixed(2)+" m/s",
      "张力 "+row[6].toFixed(2)+" N","出线量 "+row[7].toFixed(3)+" m",
      "最大曲率 "+row[8].toFixed(3)+" m⁻¹",
      "竿底 ("+(nodes[0][0]*1000).toFixed(1)+", "+(nodes[0][1]*1000).toFixed(1)+") mm",
      "转角 "+butt_deg[i].toFixed(1)+"°"].join(" · ");
  }
  function play() {
    let i=Number(slider.value);
    if(i===last) {i=0;draw(0);}
    const start=performance.now(), t0=trace[i][0], speed=Number($("playspeed").value);
    $("playcast").textContent="暂停";
    function tick(now) {
      const t=t0+(now-start)*speed/1000;
      while(i<last && trace[i+1][0]<=t) i++;
      draw(i);
      if(i===last) pauseCast();
      else playbackID=requestAnimationFrame(tick);
    }
    playbackID=requestAnimationFrame(tick);
  }
  slider.oninput=()=>{pauseCast();draw(Number(slider.value));};
  $("playcast").onclick=()=>playbackID===null?play():pauseCast();
  $("playspeed").oninput=()=>{if(playbackID!==null){pauseCast();play();}};
  for(const [id,k] of [["peakV",5],["peakT",6],["peakK",8]])
    $(id).onclick=()=>{pauseCast();draw(trace.reduce((best,r,i)=>r[k]>trace[best][k]?i:best,0));};
  ["peakForce","peakTorque","peakPower"].forEach((id,j)=>{
    $(id).onclick=()=>{pauseCast();draw(drive_peaks[j]);};
  });
  $("driveCSV").onclick=()=>{
    const header="time_s,Fx_N,Fy_N,torque_Nm,power_W,work_J,vx_m_s,vy_m_s,omega_rad_s";
    download(new Blob([header+"\n"+drive.map(row=>row.join(",")).join("\n")],
      {type:"text/csv"}),"OpenRod-drive.csv");
  };
  draw(0);
}

function showCast(result) {
  replayCast(result);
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
async function load(mode, imported, {reset = false, restore = true, job} = {}) {
  return run("正在载入设计并计算…",async live=>{
    const next=await get("/api/preset/"+mode);
    if (!baselines.has(mode)) baselines.set(mode,await get("/api/static",{case:next.case}));
    // Old workbench files exported empty variables and limits as placeholders.
    const legacy=job && !job.workbenchVersion && job.variables && job.limits &&
      !Object.keys(job.variables).length && !Object.keys(job.limits).length && job.minimize==="mass_g";
    let importedFilters;
    if (job && !legacy) {
      if (job.workbenchVersion !== undefined && job.workbenchVersion !== 2)
        throw new Error("暂不支持这个工作台文件版本。");
      const settings={case:imported,variables:job.variables,limits:job.limits,minimize:job.minimize};
      await get("/api/check",settings);
      importedFilters=filtersFor(settings);
    }
    const saved = reset ? undefined : drafts.get(mode);
    const c=imported || saved || next.case;
    let solved, problem;
    try { solved = await get("/api/static",{case:c}); }
    catch (err) {
      if (imported || !saved || !restore) throw err;
      problem = err.message;
    }
    if (!live()) return;
    if (imported || reset) searches.delete(mode);
    if (importedFilters) searches.set(mode,importedFilters);
    current = structuredClone(c);
    defaults = next;
    baseline = baselines.get(mode);
    for (const k of ["lure","fixed"]) $(k).setAttribute("aria-pressed",String(k===mode));
    clearAnalysis();
    remember(); updateProject(); editor(true); searchEditor(); inverseEditor();
    if (solved) {
      showStatic(solved);
      status(imported ? "已导入并重新计算。"+(importedFilters?"已恢复筛选条件。":"旧文件无筛选条件，已使用模板设置。") : saved ? "已恢复这支竿的草稿。" : "模板已计算，先改一个参数试试看。");
    } else {
      drawFinish();
  clearBend();
  $("seatFit").replaceChildren();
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
    const list=tokens(input);
    const values=k.endsWith(".material")?list:list.map(Number);
    if (!values.length || values.some(v=>typeof v==="number"&&!Number.isFinite(v))) throw new Error("候选值用逗号分隔，数值栏只填数字。");
    body.variables[k]=values;
  }
  for(const [k,l,h] of bounds) {
    const label=indicator(k)[1];
    if (!l.validity.valid || !h.validity.valid) throw new Error(label+"需填写有效数字。");
    if(l.value==="" && h.value==="") continue;
    const low=l.value===""?-limitEdge:Number(l.value), high=h.value===""?limitEdge:Number(h.value);
    if(low>high) throw new Error(label+"下限不能大于上限。");
    body.limits[k]=[low,high];
  }
  return body;
}
function applyChanges(changes, name="推荐方案") {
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
    status("已应用并重新计算"+name+"。");
  });
}
function valueText(key, value, signed=false) {
  const digits=indicator(key)[3];
  const small=value!==0 && Math.abs(value)<10**(-digits);
  return (signed && value>0 ? "+" : "")+(small ? value.toExponential(2) : value.toFixed(digits));
}
function changesText(row) {
  const changes=[];
  for (const [path,to] of Object.entries(row.changes)) {
    const from=path.split(".").reduce((obj,k)=>obj?.[k],current);
    if (from!==to) changes.push((searchLabels[path] || path)+"："+(from??"缺失")+" → "+to);
  }
  return changes.join(" · ") || "参数与当前设计相同";
}
function outsideText(row) {
  return row.outside.map(key=>{
    const [lo,hi]=sweepResult.limits[key], [,label,unit]=indicator(key);
    const v=row.metrics[key], under=v<lo;
    return label+(under?"低于下限 ":"高于上限 ")+(under?lo:hi)+" "+unit+
      "（相差 "+valueText(key,Math.abs(v-(under?lo:hi)))+" "+unit+"）";
  }).join("，");
}
function compare(row) {
  const dialog=$("comparison"), {current:base,goal}=sweepResult;
  const title=el("h2","方案 #"+row.id+" 与当前设计");
  title.id="compare-title";
  const close=button("关闭",()=>dialog.close());
  const head=el("div","","panel-heading");
  head.append(title,close);
  dialog.replaceChildren(head,el("p",changesText(row),"helper"));
  if(!row.feasible) dialog.append(el("p",row.error || outsideText(row),"warning"));
  if(row.metrics) {
    const grid=el("div","","compare-grid");
    grid.append(el("b","指标"),el("b","当前"),el("b","候选 / 差值"));
    for(const [key,label,unit] of indicators) {
      const a=base[key], b=row.metrics[key], delta=b-a;
      const name=el("div",label), left=el("div",valueText(key,a)), right=el("div",valueText(key,b));
      name.append(el("small",unit));
      right.append(el("small",delta===0 ? "相同" : valueText(key,delta,true)));
      for(const cell of [name,left,right]) {
        if(key===goal) cell.classList.add("goal");
        if(row.outside.includes(key)) cell.classList.add("warning");
      }
      grid.append(name,left,right);
    }
    dialog.append(grid,el("p","差值 = 候选 − 当前。高亮行是本次目标。","helper"));
  }
  const action=button("应用方案 #"+row.id,()=>{
    dialog.close();
    applyChanges(row.changes,"方案 #"+row.id);
  });
  action.className="primary";
  action.disabled=!row.feasible;
  dialog.append(action);
  dialog.showModal();
  dialog.scrollTop=0;
}
function sweepRows() {
  const result = sweepResult, host = $("sweep-table");
  if (!result || !host) return;
  const {goal}=result;
  const rows = result.rows.filter(r=>showAll || r.feasible).sort((a,b)=>
    Number(!!b.feasible)-Number(!!a.feasible) ||
    Number(!!a.error)-Number(!!b.error) ||
    (a.metrics && b.metrics && (a.metrics[goal]-b.metrics[goal] ||
      b.metrics.frequency_hz-a.metrics.frequency_hz)) || a.id-b.id);
  const size = 10, count = Math.max(1,Math.ceil(rows.length / size));
  sweepPage = Math.max(0,Math.min(sweepPage,count-1));
  const subset = rows.slice(sweepPage*size,(sweepPage+1)*size);
  host.replaceChildren();
  if (!subset.length) {
    const msg=result.rows.every(r=>r.error)
      ? "所有组合都无法计算。勾选上方选项查看原因，核对铺层与配件编号。"
      : "没有方案同时达标。可参考超限统计调整范围，或勾选上方选项查看各组差距。";
    host.append(el("p",msg,"warning"));
    return;
  }
  const [,label,unit]=indicator(goal);
  table(host,["编号",label+" "+unit,"状态","操作"],subset.map(r=>[
    "#"+r.id, r.metrics ? valueText(goal,r.metrics[goal]) : "—",
    r.id===result.best?.id ? "推荐" : r.error ? "无法计算" : r.feasible ? "达标" : r.outside.map(k=>indicator(k)[1]+"超限").join("、"),
    button(r.error?"原因":"对比",()=>compare(r),(r.error?"查看原因":"对比方案")+" #"+r.id)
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
  const {goal, best, current:base} = result;
  const [,label,unit]=indicator(goal);
  const invalid=result.rows.filter(r=>r.error).length;
  const summary=el("p",`已计算 ${result.rows.length} 组，${eligible} 组满足约束，${result.rows.length-eligible-invalid} 组超限，${invalid} 组无法计算。`,"helper");
  host.replaceChildren(summary);
  if (best) {
    const rec=el("div","","recommendation");
    rec.append(el("h3",`推荐方案 #${best.id} · 达标组合中${label}最小`));
    const delta=best.metrics[goal]-base[goal];
    const amount=el("div","","score");
    amount.append(el("strong",valueText(goal,best.metrics[goal])+" "+unit),
      el("span",delta===0 ? "与当前相同" : "比当前 "+valueText(goal,delta,true)+" "+unit));
    rec.append(amount,el("p",changesText(best)));
    const actions=el("div","","review-actions");
    const apply=button("应用推荐方案",()=>applyChanges(best.changes));
    apply.className="primary";
    actions.append(button("对比当前设计",()=>compare(best)),apply);
    rec.append(actions);
    host.append(rec,el("p","按未舍入值排序，目标相同优先一阶频率高的方案，再按编号排序。","helper"));
  }
  const reasons=[];
  for(const key of Object.keys(result.limits)) {
    const n=result.rows.filter(r=>r.outside.includes(key)).length;
    if (n) reasons.push(indicator(key)[1]+" "+n+" 组");
  }
  if (reasons.length) host.append(el("p","超限统计（可重复） · "+reasons.join(" / "),"helper"));
  const toggle=el("label","","checkline"), checkbox=el("input");
  checkbox.type="checkbox";
  toggle.append(checkbox,document.createTextNode("显示全部组合（含未达标）"));
  checkbox.onchange=()=>{ showAll=checkbox.checked; sweepPage=0; sweepRows(); };
  const resultsTable=el("div");
  resultsTable.id="sweep-table";
  host.append(toggle,resultsTable);
  sweepRows();
}
for (const mode of ["lure","fixed"]) $(mode).onclick=()=>{
  if(current?.motion.mode !== mode) load(mode);
};
$("reset").onclick=()=>{
  if (current && (JSON.stringify(current) !== JSON.stringify(defaults.case) || searches.has(current.motion.mode)) &&
      !window.confirm("恢复这支竿的模板？当前参数和筛选条件会丢失，另一种竿型的草稿不受影响。")) return;
  load(current?.motion.mode || "lure",undefined,{reset:true});
};
$("calculate").onclick=()=>calculate();
$("preview").onclick=()=>calculate(true);
$("cast").onclick=()=>current&&run("正在积分抛投过程…",async live=>{
  const result=await get("/api/cast",{case:current});
  if(live()){showCast(result);status("抛投计算完成。结果未进行实物校准。");}
});
$("sweep").onclick=()=>current&&run("正在枚举并筛选候选设计…",async live=>{
  const job=buildSearch();
  const result=await get("/api/sweep",job);
  result.goal=job.minimize;
  result.limits=job.limits;
  if(live()){showSweep(result);status("候选组合计算完成。");}
});
$("draft").onclick=()=>current&&run("正在生成制造草稿…",async live=>{
  const blob=await get("/api/draft",{case:current},true);
  if(live()){download(blob,"OpenRod-manufacturing-draft.zip");status("制造草稿已生成。");}
});
$("export").onclick=$("export-page").onclick=()=>{
  if(!current)return;
  run("正在检查设计和筛选条件…",async live=>{
    const job={workbenchVersion:2,...buildSearch()};
    await get("/api/check",job);
    if(!live()) return;
    const blob=new Blob([JSON.stringify(job)],{type:"application/json"});
    if(blob.size>262144) throw new Error("设计文件超过 256 KB，请精简目录。");
    download(blob,"OpenRod-design.json");
    status("已保存设计与筛选条件。");
  });
};
$("import").onclick=()=>$("file").click();
$("file").onchange=async ()=>{
  const f=$("file").files[0]; $("file").value="";
  if(!f)return;
  try{
    if(f.size>262144)throw new Error("JSON 文件大于 256 KB。");
    const data=JSON.parse(await f.text()), next=data.case||data;
    if(!["lure","fixed"].includes(next.motion?.mode))throw new Error("JSON 里缺少有效的抛投模式。");
    const job=data.case && ["variables","minimize","limits","workbenchVersion"].some(k=>Object.hasOwn(data,k)) ? data : undefined;
    await load(next.motion.mode,next,{job});
  }catch(e){status(e.message,"error");}
};
// 反推设计：从静载目标反推芯模直径和铺层起止位置
// 竿底按「举竿角度」夹住，竿尖挂重竖直向下。图上画的是竿的真实形状（等比例），
// y 向下为正；目标点的「下垂」是该点在竿底以下多少 mm（在竿底以上为负）。
const invColors=["#08735c","#bb720e","#3a5fb0","#9b3d8f","#5d7d1e","#a33b3b","#2f7f8f","#7a5a2a"];
const inv={targets:[],base:null,baseKey:"",baseSeq:0,candidate:null,result:null,fields:[],drag:null,colors:new Map(),anim:null};
const caseKey=(load,angle)=>load+"@"+angle;
function invColor(load) {
  if (!inv.colors.has(load)) inv.colors.set(load, invColors[inv.colors.size%invColors.length]);
  return inv.colors.get(load);
}
function invAngle() {
  const a=$("inv-angle-num").valueAsNumber;
  return Number.isFinite(a) ? Math.max(0,Math.min(90,a)) : 0;
}
function invLoad() {
  const g=$("inv-load").valueAsNumber;
  return g>0 && g<=20000 ? g : null;
}
function inverseVariables() {
  if (!current) return [];
  const d=current.design, L=d.length_mm, out=[];
  const [root,tip]=d.mandrel_mm;
  out.push(["design.mandrel_mm.0","芯模根径 mm",root,+(root*.8).toFixed(2),+Math.min(150,root*1.2).toFixed(2),true,0.01]);
  out.push(["design.mandrel_mm.1","芯模梢径 mm",tip,+(tip*.8).toFixed(2),+Math.min(150,tip*1.2).toFixed(2),true,0.01]);
  d.plies.forEach((ply,i)=>{
    const name="第 "+(i+1)+" 层"+(ply.role?"（"+ply.role+"）":"");
    const [a,b]=ply.span_mm;
    out.push(["design.plies."+i+".span_mm.0",name+"起点 mm",a,0,L,false,1]);
    out.push(["design.plies."+i+".span_mm.1",name+"终点 mm",b,0,L,false,1]);
  });
  return out;
}
// 要画的挂重/角度组合：目标点用到的，加上滑块当前的那一组
function invCases() {
  const seen=new Map();
  for (const t of inv.targets) seen.set(caseKey(t.load_g,t.angle_deg),{load_g:t.load_g,angle_deg:t.angle_deg});
  const act=$("inv-action-on").checked ? inv.actionCase : null;
  if (act) seen.set(caseKey(act.load_g,act.angle_deg),{load_g:act.load_g,angle_deg:act.angle_deg});
  const g=invLoad();
  if (g) seen.set(caseKey(g,invAngle()),{load_g:g,angle_deg:invAngle()});
  return [...seen.values()].slice(0,8);
}
function inverseEditor() {
  const host=$("inv-vars");
  host.replaceChildren();
  const make=()=>{
    const t=document.createElement("table"); t.className="invvars";
    const tr=t.createTHead().insertRow();
    for (const h of ["参数","值","下限","上限"]) tr.append(el("th",h));
    return t;
  };
  const main=make(), more=make();
  const fold=document.createElement("details");
  fold.append(el("summary","更多：铺层起止位置"),more);
  inv.fields=inverseVariables().map(([path,label,value,lo,hi,on,step])=>{
    const row=(path.includes("plies")?more:main).insertRow();
    const box=document.createElement("input"); box.type="checkbox"; box.checked=on;
    const name=el("label"); name.append(box," "+label);
    row.insertCell().append(name);
    const inputs=[value,lo,hi].map((v,k)=>{
      const input=document.createElement("input");
      input.type="number"; input.step="any"; input.value=v;
      input.setAttribute("aria-label",label+["值","下限","上限"][k]);
      row.insertCell().append(input);
      return input;
    });
    return {path,label,box,value:inputs[0],low:inputs[1],high:inputs[2],original:value,step};
  });
  host.append(main, fold);
  if (!inv.targets.length && current) inv.seed=true;
  stopAnim(false);
  dropBase();
  invClear();
  refreshBase();
}
function invClear(note) {
  inv.result=null; inv.candidate=null;
  $("inverseout").replaceChildren();
  $("inverseempty").hidden=false;
  if (note) $("inverseempty").querySelector("p").textContent=note;
  drawInv();
}
function invChanged() {
  invClear("输入改过了，请重新反推或出图。");
}
function syncText() {
  inv.textError=null;
  $("inv-targets").value=inv.targets.map(t=>[t.load_g, t.angle_deg||"", t.x_mm ?? "", +t.drop_mm.toFixed(1)].join(", ")).join("\n");
}
function readText() {
  const out=[];
  const lines=$("inv-targets").value.split(/\n/).map(v=>v.trim()).filter(Boolean);
  for (const [i,line] of lines.entries()) {
    const f=line.split(/[,，\t]/).map(v=>v.trim());
    const load=Number(f[0]), angle=f[1]?Number(f[1]):0, pos=Number(f[2]), drop=Number(f[3]);
    const pos_ok=v=>Number.isFinite(v) && v>0;
    if (f.length!==4 || !f[0] || !f[3] || !pos_ok(load) || load>20000 || !Number.isFinite(angle) || angle<0 || angle>90
        || !Number.isFinite(drop) || (f[2] && !pos_ok(pos)))
      throw new Error("请检查目标第 "+(i+1)+" 行：挂重, 角度(可空), 位置(可空), 下垂。");
    out.push({load_g:load,angle_deg:angle,x_mm:f[2]?pos:null,drop_mm:drop});
  }
  return out;
}
function invFlags() {
  return {bare:$("inv-specimen").value==="bare",gravity:$("inv-gravity").checked};
}
// 调性（快慢调）：弯曲中心离竿尖占全长的比例，越小越快
function actionName(a) {
  if (a==null || !Number.isFinite(a)) return "—";
  const name=a<=0.2?"超快调，约 8:2":a<=0.3?"快调，约 7:3":a<=0.4?"中快调，约 6:4":a<=0.5?"中调，约 5:5":"慢调";
  return a.toFixed(2)+"（"+name+"）";
}
function actionTarget() {
  if (!$("inv-action-on").checked) return null;
  if (!inv.actionCase) actionCaseNow();
  if (!inv.actionCase) throw new Error("调性目标需要先填挂重。");
  return {action:$("inv-action-target").valueAsNumber,...inv.actionCase};
}
function updateActionReadout() {
  const box=$("inv-action-now");
  if (!current) return box.textContent="";
  const g=invLoad(), a=invAngle();
  const base=g && findCurve(inv.base,g,a), cand=g && findCurve(inv.candidate,g,a);
  box.textContent = !g ? "填好挂重后显示调性。" :
    `举竿 ${a}°、挂 ${g} g 时：当前设计 ${actionName(base?.action)}`+(cand?`，新设计 ${actionName(cand.action)}`:"");
  $("inv-action-label").textContent=actionName($("inv-action-target").valueAsNumber)+
    (inv.actionCase?`，按 ${inv.actionCase.load_g} g、${inv.actionCase.angle_deg}° 计算`:"");
}
function apiTargets() {
  if (inv.textError) throw new Error(inv.textError);
  const targets=inv.targets.map(t=>{
    const o={load_g:t.load_g,drop_mm:+t.drop_mm.toFixed(2)};
    if (t.angle_deg) o.angle_deg=t.angle_deg;
    if (t.x_mm!=null) o.x_mm=t.x_mm;
    return o;
  });
  if ($("inv-mass").value!=="") {
    if (!$("inv-mass").validity.valid) throw new Error("目标竿重需填写有效数字。");
    targets.push({mass_g:$("inv-mass").valueAsNumber});
  }
  const act=actionTarget();
  if (act) targets.push(act);
  return targets;
}
function dropBase() { inv.base=null; inv.baseKey=""; inv.baseSeq++; }
async function refreshBase() {
  if (!current || needsStatic) { dropBase(); return drawInv(); }
  const cases=invCases();
  if (!cases.length) { dropBase(); return drawInv(); }
  const key=JSON.stringify([version,cases,invFlags()]);
  if (key===inv.baseKey) return drawInv();
  inv.baseKey=key;
  // 条件变了：保留同条件下已有的曲线，撤掉对不上的，再等新数据
  const keep=new Set(cases.map(c=>caseKey(c.load_g,c.angle_deg)));
  if (inv.base) inv.base={...inv.base,curves:inv.base.curves.filter(c=>keep.has(caseKey(c.load_g,c.angle_deg)) && inv.base.flags===JSON.stringify(invFlags()) && inv.base.version===version)};
  drawInv();
  const seq=++inv.baseSeq, asked=version;
  try {
    const flags=invFlags();
    const data=await get("/api/curves",{case:current,cases,...flags});
    if (seq!==inv.baseSeq || asked!==version) return;
    inv.base={...data,flags:JSON.stringify(flags),version:asked};
    if (inv.seed && !inv.targets.length) {
      inv.seed=false;
      const c=data.curves[0], end=c.points.at(-1);
      inv.targets.push({load_g:c.load_g,angle_deg:c.angle_deg,x_mm:null,drop_mm:end[1]});
      syncText();
    }
    drawInv();
  } catch (e) {
    if (seq!==inv.baseSeq) return;
    inv.baseKey=""; status(e.message,"error");
  }
}
// 曲线点为 [x, y, s]；按弧长 s 插值出该点的 [x, y]
function curveAt(points, s) {
  let lo=0, hi=points.length-1;
  if (s>=points[hi][2]) return points[hi];
  while (hi-lo>1) { const m=(lo+hi)>>1; if (points[m][2]<s) lo=m; else hi=m; }
  const a=points[lo], b=points[hi], r=(s-a[2])/(b[2]-a[2]);
  return [a[0]+(b[0]-a[0])*r, a[1]+(b[1]-a[1])*r, s];
}
function niceStep(range, count) {
  const raw=range/count, p=10**Math.floor(Math.log10(raw));
  return [1,2,2.5,5,10].map(m=>m*p).find(v=>v>=raw);
}
function findCurve(set, load, angle) {
  return set?.curves.find(c=>c.load_g===load && c.angle_deg===angle);
}
// 坐标框：等比例，包含所有曲线、目标点和参考线
function invFrame(extraPoints=[]) {
  const L=current.design.length_mm;
  let x0=0,x1=L*0.25,y0=-L*0.1,y1=L*0.1;
  const take=([x,y])=>{x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y);};
  const ang=invAngle()*Math.PI/180;
  take([L*Math.cos(ang),-L*Math.sin(ang)]);
  for (const set of [inv.base,inv.candidate]) for (const c of set?.curves||[]) c.points.forEach(take);
  for (const t of inv.targets) take([0,t.drop_mm]);
  extraPoints.forEach(take);
  const Wd=660, Ht=430, pad={l:58,r:20,t:34,b:40};
  const W=Wd-pad.l-pad.r, H=Ht-pad.t-pad.b;
  const mx=(x1-x0)*0.04+10, my=(y1-y0)*0.06+10;
  x0-=mx; x1+=mx; y0-=my; y1+=my;
  const k=Math.min(W/(x1-x0),H/(y1-y0));
  const ox=pad.l+(W-k*(x1-x0))/2, oy=pad.t+(H-k*(y1-y0))/2;
  return {L,Wd,Ht,pad,W,H,k,x0,x1,y0,y1,X:x=>ox+k*(x-x0),Y:y=>oy+k*(y-y0),
          inv:(px,py)=>[(px-ox)/k+x0,(py-oy)/k+y0]};
}
function drawReference(n, f, angle) {
  const {L,X,Y,x0,x1,y0,y1,pad,Wd,Ht}=f;
  const step=niceStep(Math.max(x1-x0,y1-y0),8);
  for (let x=Math.ceil(x0/step)*step;x<=x1;x+=step) {
    svgNode(n,"path",{d:`M${X(x)} ${Y(y0)}V${Y(y1)}`,stroke:"#e2ebe5"});
    svgNode(n,"text",{x:X(x),y:Y(y1)+14,"text-anchor":"middle","font-size":10,fill:"#6b746f"},Math.round(x));
  }
  for (let y=Math.ceil(y0/step)*step;y<=y1;y+=step) {
    svgNode(n,"path",{d:`M${X(x0)} ${Y(y)}H${X(x1)}`,stroke:"#e2ebe5"});
    svgNode(n,"text",{x:X(x0)-5,y:Y(y)+4,"text-anchor":"end","font-size":10,fill:"#6b746f"},Math.round(y));
  }
  // 水平线、竖直线和角度参考射线（30°、45°、60°、90°）
  svgNode(n,"path",{d:`M${X(x0)} ${Y(0)}H${X(x1)}`,stroke:"#41564d","stroke-width":1.4});
  svgNode(n,"text",{x:X(x1)-4,y:Y(0)-5,"text-anchor":"end","font-size":10,fill:"#41564d"},"水平线 0°");
  for (const a of [30,45,60,90]) {
    const r=L*1.02, t=a*Math.PI/180, ex=r*Math.cos(t), ey=-r*Math.sin(t);
    svgNode(n,"path",{d:`M${X(0)} ${Y(0)}L${X(ex)} ${Y(ey)}`,stroke:"#c9d6ce","stroke-dasharray":"3 5"});
    svgNode(n,"text",{x:X(ex)+(a===90?4:2),y:Y(ey)+(a===90?10:-2),"font-size":10,fill:"#7d8a83"},a+"°");
  }
  // 未受力时的竿（当前举竿角度）和导环位置
  const t=angle*Math.PI/180, ux=Math.cos(t), uy=-Math.sin(t);
  svgNode(n,"path",{d:`M${X(0)} ${Y(0)}L${X(L*ux)} ${Y(L*uy)}`,stroke:"#41564d","stroke-dasharray":"8 4","stroke-width":1.2,opacity:.7});
  if (angle>0) svgNode(n,"text",{x:X(L*ux)+4,y:Y(L*uy)-4,"font-size":10,fill:"#41564d"},"未受力 "+angle+"°");
  for (const part of current.design.parts||[]) for (const s of part.positions_mm||[]) {
    const g=svgNode(n,"g");
    svgNode(g,"circle",{cx:X(s*ux),cy:Y(s*uy),r:2.2,fill:"#81968b"});
    svgNode(g,"title",{},part.id+" · "+s+" mm");
  }
  // 竿底夹具
  svgNode(n,"rect",{x:X(0)-6,y:Y(0)-6,width:12,height:12,fill:"#41564d",transform:`rotate(${-angle} ${X(0)} ${Y(0)})`});
}
function drawInv() {
  const host=$("inv-plot");
  if (!current) return host.replaceChildren();
  updateActionReadout();
  if (inv.anim) return;
  const f=invFrame();
  inv.view=f;
  const n=svg("inv-plot",f.Ht,"弯曲形状与目标点：竿的真实形状，y 向下");
  svgNode(n,"rect",{x:0,y:0,width:f.Wd,height:f.Ht,fill:"transparent",class:"inv-bg"});
  const angle=invAngle();
  drawReference(n,f,angle);
  const {X,Y}=f;
  // 曲线：当前设计虚线，反推/预览设计实线；不是当前角度的组合画淡一些
  for (const [set,dash,width] of [[inv.base,"6 4",1.8],[inv.candidate,"",2.8]]) for (const c of set?.curves||[]) {
    const here=c.angle_deg===angle;
    svgNode(n,"polyline",{fill:"none",stroke:invColor(c.load_g),"stroke-width":width,"stroke-dasharray":dash,
      opacity:(here?1:.35)*(dash&&inv.candidate?.curves.length?0.6:1),points:c.points.map(([x,y])=>X(x)+","+Y(y)).join(" ")});
    if (!(dash && inv.candidate?.curves.some(d=>d.load_g===c.load_g&&d.angle_deg===c.angle_deg))) {
      const end=c.points.at(-1);
      svgNode(n,"text",{x:X(end[0])+6,y:Y(end[1])+4,"font-size":10,fill:invColor(c.load_g),opacity:here?1:.5},c.load_g+" g"+(c.angle_deg?" · "+c.angle_deg+"°":""));
    }
  }
  // 目标点：横向位置取自对应曲线上的同一点，纵向是目标下垂
  inv.targets.forEach((t,i)=>{
    const color=invColor(t.load_g), here=t.angle_deg===angle;
    const ref=findCurve(inv.candidate,t.load_g,t.angle_deg)||findCurve(inv.base,t.load_g,t.angle_deg);
    const s=t.x_mm??f.L, a=t.angle_deg*Math.PI/180;
    const p=ref?curveAt(ref.points,s):[s*Math.cos(a),-s*Math.sin(a)];
    if (ref) {
      const diff=p[1]-t.drop_mm;
      svgNode(n,"path",{d:`M${X(p[0])} ${Y(p[1])}V${Y(t.drop_mm)}`,stroke:color,"stroke-dasharray":"2 3",opacity:here?1:.4});
      if (Math.abs(diff)>=0.5) svgNode(n,"text",{x:X(p[0])-10,y:(Y(p[1])+Y(t.drop_mm))/2+4,"text-anchor":"end","font-size":10,fill:color,opacity:here?1:.5},(diff>0?"+":"")+diff.toFixed(1));
    }
    svgNode(n,"path",{d:`M${X(0)} ${Y(t.drop_mm)}H${X(p[0])}`,stroke:color,"stroke-dasharray":"1 4",opacity:here?.6:.2});
    const c=svgNode(n,"circle",{cx:X(p[0]),cy:Y(t.drop_mm),r:7.5,fill:"#fff",stroke:color,"stroke-width":3,tabindex:0,class:"inv-point",opacity:here?1:.45,
      role:"slider","aria-label":`目标 ${i+1}：举竿 ${t.angle_deg}°，挂 ${t.load_g} g，${t.x_mm==null?"竿尖":t.x_mm+" mm 处"}，在竿底以下 ${t.drop_mm.toFixed(1)} mm`});
    c.dataset.index=i;
    svgNode(c,"title",{},`举竿 ${t.angle_deg}° · 挂 ${t.load_g} g · ${t.x_mm==null?"竿尖":t.x_mm+" mm"} · 竿底以下 ${t.drop_mm.toFixed(1)} mm`);
  });
  // 图例
  const lg=svgNode(n,"g"), ly=14, lx=f.Wd-f.pad.r;
  svgNode(lg,"path",{d:`M${lx-262} ${ly-4}h22`,stroke:"#41564d","stroke-dasharray":"6 4","stroke-width":1.8});
  svgNode(lg,"text",{x:lx-236,y:ly,"font-size":10,fill:"#41564d"},"当前设计");
  svgNode(lg,"path",{d:`M${lx-180} ${ly-4}h22`,stroke:"#41564d","stroke-width":2.8});
  svgNode(lg,"text",{x:lx-154,y:ly,"font-size":10,fill:"#41564d"},"反推/预览");
  svgNode(lg,"circle",{cx:lx-88,cy:ly-4,r:5,fill:"#fff",stroke:"#41564d","stroke-width":2});
  svgNode(lg,"text",{x:lx-78,y:ly,"font-size":10,fill:"#41564d"},"目标点");
  svgNode(n,"text",{x:f.pad.l,y:ly,"font-size":10,fill:"#4f605a"},"单位 mm，等比例，向下为正");
}
function svgPoint(evt) {
  const svgEl=$("inv-plot").querySelector("svg"), pt=svgEl.createSVGPoint();
  pt.x=evt.clientX; pt.y=evt.clientY;
  const p=pt.matrixTransform(svgEl.getScreenCTM().inverse());
  return inv.view.inv(p.x,p.y);
}
// 鼠标位置 → 弧长：投影到参考曲线上最近的线段（二维），竖直或卷曲时也可靠；
// 没有曲线时按未受力直线投影
function stationFor(load, angle, x, y) {
  const L=current.design.length_mm;
  const ref=findCurve(inv.candidate,load,angle)||findCurve(inv.base,load,angle);
  if (!ref) {
    const a=angle*Math.PI/180;
    return Math.max(1,Math.min(L,x*Math.cos(a)-y*Math.sin(a)));
  }
  let best=0, d=Infinity;
  const P=ref.points;
  for (let i=0;i<P.length-1;i++) {
    const [ax,ay,as]=P[i], [bx,by,bs]=P[i+1], ux=bx-ax, uy=by-ay, uu=ux*ux+uy*uy;
    const u=uu>0?Math.max(0,Math.min(1,((x-ax)*ux+(y-ay)*uy)/uu)):0;
    const px=ax+u*ux, py=ay+u*uy, e=(px-x)**2+(py-y)**2;
    if (e<d) { d=e; best=as+u*(bs-as); }
  }
  return best;
}
function placeTarget(t, s, y, snap=true) {
  // 鼠标：靠近竿尖 1% 内吸附到竿尖，其余按 5 mm 取整；键盘：按 1 mm 精确移动，不吸附
  const L=current.design.length_mm;
  y=Math.max(-L,Math.min(L,y));
  let x=snap ? (s>=L*0.99 ? L : Math.round(s/5)*5) : Math.round(s);
  x=Math.max(1,Math.min(L,x));
  t.x_mm = x>=L ? null : x;
  t.drop_mm=Math.round(y*10)/10;
}
$("inv-plot").addEventListener("pointerdown",evt=>{
  if (running || inv.anim || !inv.view) return;
  const c=evt.target.closest(".inv-point");
  if (c) {
    evt.preventDefault();
    inv.drag={index:+c.dataset.index,moved:false,id:evt.pointerId,frame:inv.view};
    $("inv-plot").setPointerCapture(evt.pointerId);
    return;
  }
  if (!evt.target.closest(".inv-bg")) return;
  const load=invLoad();
  if (!load) return status("请先填写 0.1–20000 g 的挂重。","error");
  if (inv.targets.length>=11) return status("最多 11 个目标点。","error");
  const [x,y]=svgPoint(evt), t={load_g:load,angle_deg:invAngle()};
  placeTarget(t,stationFor(load,t.angle_deg,x,y),y);
  inv.targets.push(t);
  syncText(); invChanged(); refreshBase();
});
$("inv-plot").addEventListener("pointermove",evt=>{
  if (!inv.drag || evt.pointerId!==inv.drag.id) return;
  // 拖动时锁住坐标框，免得图跟着缩放
  const keep=inv.view; inv.view=inv.drag.frame;
  const [x,y]=svgPoint(evt); inv.view=keep;
  const t=inv.targets[inv.drag.index];
  // 普通拖动只改下垂，保持测量位置；按住 Shift 拖动则沿竿身移动测量位置
  if (evt.shiftKey) placeTarget(t,stationFor(t.load_g,t.angle_deg,x,y),y);
  else placeTarget(t,t.x_mm??current.design.length_mm,y,false);
  inv.drag.moved=true;
  drawInv();
});
function endDrag(evt) {
  if (!inv.drag || evt.pointerId!==inv.drag.id) return;
  const moved=inv.drag.moved;
  inv.drag=null;
  if (!moved) return;
  syncText(); invChanged();
  if ($("inv-auto").checked) runInverse();
}
$("inv-plot").addEventListener("pointerup",endDrag);
$("inv-plot").addEventListener("pointercancel",endDrag);
$("inv-plot").addEventListener("dblclick",evt=>{
  const c=evt.target.closest(".inv-point");
  if (!c || running || inv.anim) return;
  inv.targets.splice(+c.dataset.index,1);
  syncText(); invChanged(); refreshBase();
});
$("inv-plot").addEventListener("keydown",evt=>{
  const c=evt.target.closest(".inv-point");
  if (!c || running || inv.anim) return;
  const t=inv.targets[+c.dataset.index], d=evt.shiftKey?10:1, L=current.design.length_mm;
  const moves={ArrowUp:[0,-d],ArrowDown:[0,d],ArrowLeft:[-d,0],ArrowRight:[d,0]};
  if (evt.key==="Delete"||evt.key==="Backspace") { evt.preventDefault(); inv.targets.splice(+c.dataset.index,1); syncText(); invChanged(); refreshBase(); return; }
  if (!moves[evt.key]) return;
  evt.preventDefault();
  const [ds,dy]=moves[evt.key];
  placeTarget(t,(t.x_mm??L)+ds*5,t.drop_mm+dy,false);
  syncText(); invChanged();
  const again=$("inv-plot").querySelector(`.inv-point[data-index="${c.dataset.index}"]`);
  if (again) again.focus();
});
function buildInverse() {
  const targets=apiTargets();
  if (!targets.length) throw new Error("请至少放一个目标点，或填写目标竿重。");
  const variables={};
  for (const f of inv.fields) {
    if (!f.box.checked) continue;
    const a=f.low.valueAsNumber, b=f.high.valueAsNumber;
    if (!Number.isFinite(a) || !Number.isFinite(b) || a>=b) throw new Error(f.label+"的范围不对：下限要小于上限。");
    variables[f.path]=[a,b];
  }
  if (!Object.keys(variables).length) throw new Error("请至少勾选一个可调参数。");
  return {case:current,variables,targets,cases:invCases(),...invFlags()};
}
function changedValues() {
  const changes={};
  for (const f of inv.fields) {
    const v=f.value.valueAsNumber;
    if (!Number.isFinite(v)) throw new Error(f.label+"的值需填写数字。");
    if (v!==f.original) changes[f.path]=v;
  }
  return changes;
}
function withChanges(changes) {
  const candidate=structuredClone(current);
  for (const [path,value] of Object.entries(changes)) {
    const bits=path.split("."), leaf=bits.pop();
    bits.reduce((obj,key)=>obj[key],candidate)[leaf]=value;
  }
  return candidate;
}
function showInverse(res, mode) {
  const host=$("inverseout");
  host.replaceChildren();
  $("inverseempty").hidden=true;
  const labels=Object.fromEntries(inv.fields.map(f=>[f.path,f.label]));
  if (mode==="solve") {
    host.append(el("p",res.reached ? "凑到了：所有目标都在容差内（下垂 ±1 mm，竿重 ±0.5 g，调性 ±0.01）。"
      : "没能完全凑到。下面是这次搜索找到的最佳方案"+(res.termination==="rounding"?"（按制造精度取整后略超容差）":"")+"。"));
    if (res.underdetermined || !res.identifiable)
      host.append(el("p","提示：目标点比勾选的参数少，或者在这个方案附近，这些目标还确定不了每个参数，可能有别的组合也差不多。想要更确定的答案，可以多放一个不同挂重、不同角度或不同位置的点，或者填上竿重。","helper"));
    if (!res.reached && res.at_bound.length) host.append(el("p","碰到范围边界的参数："+res.at_bound.map(p=>labels[p]||p).join("、")+"。放宽范围也许能更接近目标。","helper"));
  } else host.append(el("p","按左边填的参数值画出的弯曲形状。"));
  const tgt=apiTargets();
  const fmt=(v,u)=>v==null||!Number.isFinite(v)?"—":v.toFixed(1)+" "+u;
  const af=v=>v==null||!Number.isFinite(v)?"—":v.toFixed(2);
  const rows=tgt.map((t,i)=>"mass_g" in t
    ? ["竿重","—","—",t.mass_g+" g",fmt(res.start?.[i],"g"),fmt(res.predicted?.[i],"g")]
    : "action" in t ? [t.load_g+" g",(t.angle_deg||0)+"°","调性",af(t.action),af(res.start?.[i]),af(res.predicted?.[i])]
    : [t.load_g+" g",(t.angle_deg||0)+"°",t.x_mm ?? "竿尖",t.drop_mm+" mm",fmt(res.start?.[i],"mm"),fmt(res.predicted?.[i],"mm")]);
  if (rows.length) { const t1=el("div"); host.append(t1); table(t1,["挂重","举竿角度","位置 mm","目标下垂","当前设计",mode==="solve"?"反推设计":"这组参数"],rows); }
  if (Number.isFinite(res.mass_g)) host.append(el("p","这组参数的竿重："+res.mass_g.toFixed(1)+" g（"+($("inv-specimen").value==="bare"?"裸胚":"成品")+"）","helper"));
  const changes=Object.entries(res.changes).filter(([p,v])=>v!==inv.fields.find(f=>f.path===p)?.original);
  const t2=el("div"); host.append(t2);
  table(t2,["参数","当前","新值"],changes.length?changes.map(([p,v])=>[labels[p]||p,inv.fields.find(f=>f.path===p).original,v]):[["参数没有变化","",""]]);
  if (changes.length) host.append(button("采用这个设计",()=>applyChanges(Object.fromEntries(changes),mode==="solve"?"反推设计":"预览设计")));
}
function runInverse() {
  if (!current) return;
  stopAnim();
  run("正在反推设计…",async live=>{
    invClear();
    const job=buildInverse();
    const res=await get("/api/inverse",job);
    if(!live()) return;
    res.predicted=res.targets.map(t=>t.predicted);
    inv.result=res; inv.candidate={curves:res.curves||[]};
    // 反推以当前设计为底稿：没参与反推的参数回到当前值，参数栏与结果始终是同一个设计
    for (const f of inv.fields) f.value.value = f.path in res.changes ? res.changes[f.path] : f.original;
    showInverse(res,"solve"); drawInv();
    status(res.reached?"反推完成。":"反推完成，但没能完全满足目标。");
  });
}
$("inverse").onclick=runInverse;
$("inv-preview").onclick=()=>current&&(stopAnim(),run("正在按这些值计算弯曲…",async live=>{
  invClear();
  const changes=changedValues();
  const cases=invCases(), targets=apiTargets();
  if (!cases.length) throw new Error("请先放一个目标点，或填写挂重。");
  const body={cases,targets,...invFlags()};
  const data=await get("/api/curves",{case:withChanges(changes),...body});
  const before=await get("/api/curves",{case:current,...body});
  if(!live()) return;
  inv.candidate=data;
  showInverse({...data,changes,start:before.predicted},"preview"); drawInv();
  status("已按这些值画出弯曲形状。");
}));
// —— 播放：挂重 0→断裂→0，或举竿角度 0→90°（或断裂角）→0 ——
function stopAnim(redraw=true) {
  if (!inv.anim) return;
  cancelAnimationFrame(inv.anim.raf);
  inv.anim=null;
  $("inv-stop").hidden=true;
  $("inv-animnote").textContent="";
  if (redraw) drawInv();
}
function ratioColor(r) {
  // 绿 → 橙 → 红：最大应变占断裂应变的比例
  const t=Math.max(0,Math.min(1,r));
  const mix=(a,b,u)=>a.map((v,i)=>Math.round(v+(b[i]-v)*u));
  const c=t<0.6?mix([8,115,92],[187,116,14],t/0.6):mix([187,116,14],[190,40,40],(t-0.6)/0.4);
  return `rgb(${c.join(",")})`;
}
function drawFrame(seq, frame, atTop) {
  const pts=seq.frames.flatMap(f=>f.points);
  if (!seq.box) seq.box=invFrame(pts);
  const f=seq.box, {X,Y}=f;
  const n=svg("inv-plot",f.Ht,"弯曲动画");
  drawReference(n,f,frame.angle_deg);
  const color=ratioColor(frame.ratio);
  svgNode(n,"polyline",{fill:"none",stroke:color,"stroke-width":3.2,"stroke-linecap":"round",
    points:frame.points.map(([x,y])=>X(x)+","+Y(y)).join(" ")});
  const [wx,wy]=frame.worst_xy;
  const broke=atTop && seq.end==="break";
  if (broke) {
    const r=9;
    svgNode(n,"path",{d:`M${X(wx)-r} ${Y(wy)-r}L${X(wx)+r} ${Y(wy)+r}M${X(wx)+r} ${Y(wy)-r}L${X(wx)-r} ${Y(wy)+r}`,stroke:"#be2828","stroke-width":3});
    svgNode(n,"text",{x:X(wx)+12,y:Y(wy)-8,"font-size":13,"font-weight":700,fill:"#be2828"},"断裂");
  } else svgNode(n,"circle",{cx:X(wx),cy:Y(wy),r:4.5,fill:color});
  const tip=frame.points.at(-1);
  svgNode(n,"path",{d:`M${X(tip[0])} ${Y(tip[1])}v${Math.min(40,f.Ht-Y(tip[1])-10)}`,stroke:"#41564d","stroke-width":1});
  svgNode(n,"rect",{x:0,y:0,width:f.Wd,height:24,fill:"rgba(255,255,255,.88)"});
  svgNode(n,"text",{x:f.pad.l,y:16,"font-size":12,fill:"#41564d"},
    `举竿 ${frame.angle_deg.toFixed(1)}° · 挂重 ${Math.round(frame.load_g)} g · 最大应变为断裂值的 ${(frame.ratio*100).toFixed(0)}%（距竿底 ${Math.round(frame.worst_mm)} mm）`);
}
// 按时间播放：上升、停顿、回落各自的时长由速度选项决定，帧与帧之间线性插值，看起来连续
function lerpFrame(a, b, u) {
  const mix=(x,y)=>x+(y-x)*u;
  return {load_g:mix(a.load_g,b.load_g),angle_deg:mix(a.angle_deg,b.angle_deg),ratio:mix(a.ratio,b.ratio),
    worst_mm:u<0.5?a.worst_mm:b.worst_mm,worst_xy:u<0.5?a.worst_xy:b.worst_xy,
    points:a.points.map((p,i)=>[mix(p[0],b.points[i][0]),mix(p[1],b.points[i][1])])};
}
function frameAt(up, x) {
  // x 从 0 到 1 对应第一帧到最后一帧
  const pos=Math.max(0,Math.min(1,x))*(up.length-1), i=Math.min(up.length-2,Math.floor(pos));
  return lerpFrame(up[i],up[i+1],pos-i);
}
function playAnim(seq) {
  const up=seq.frames;
  const rise=(Number($("inv-speed").value)||8)*1000, hold=Math.max(1500,rise*0.3);
  inv.anim={seq,start:null};
  $("inv-stop").hidden=false;
  const top=up.at(-1);
  $("inv-animnote").textContent = seq.mode==="load"
    ? (seq.end==="break" ? `举竿 ${top.angle_deg}° 时，约 ${Math.round(top.load_g)} g 达到断裂应变，位置在距竿底 ${Math.round(top.worst_mm)} mm 处。` : `挂到 ${Math.round(top.load_g)} g 还没达到断裂应变。`)
    : (seq.end==="break" ? `挂 ${Math.round(top.load_g)} g 时，举到约 ${top.angle_deg.toFixed(1)}° 达到断裂应变，位置在距竿底 ${Math.round(top.worst_mm)} mm 处。` : `挂 ${Math.round(top.load_g)} g 能一直举到 90°，最大应变为断裂值的 ${(top.ratio*100).toFixed(0)}%。`);
  $("inv-animnote").textContent += ` 断裂按最大纤维应变 ${(seq.strain_limit*100).toFixed(2)}% 估算，这是示例值，需要实测校准。`;
  const tick=time=>{
    if (!inv.anim || inv.anim.seq!==seq) return;
    if (inv.anim.start==null) inv.anim.start=time;
    const t=time-inv.anim.start;
    if (t<rise) drawFrame(seq,frameAt(up,t/rise),false);
    else if (t<rise+hold) drawFrame(seq,top,true);
    else if (t<2*rise+hold) drawFrame(seq,frameAt(up,1-(t-rise-hold)/rise),false);
    else { inv.anim=null; $("inv-stop").hidden=true; drawInv(); return; }
    inv.anim.raf=requestAnimationFrame(tick);
  };
  inv.anim.raf=requestAnimationFrame(tick);
}
async function startAnim(mode) {
  if (!current || running) return;
  stopAnim(false);
  const limit=$("inv-limit").valueAsNumber;
  if (!(limit>=0.05 && limit<=5)) return status("断裂应变请填 0.05–5 %。","error");
  const load=invLoad();
  if (mode==="angle" && !load) return status("角度播放需要先填挂重。","error");
  run(mode==="load"?"正在计算挂重从 0 到断裂的过程…":"正在计算举竿角度从 0° 增大的过程…",async live=>{
    const seq=await get("/api/animate",{case:current,mode,load_g:load||0,angle_deg:invAngle(),strain_limit_pct:limit,...invFlags()});
    if (!live()) return;
    playAnim(seq);
    status("正在播放。");
  });
}
$("inv-play-load").onclick=()=>startAnim("load");
$("inv-play-angle").onclick=()=>startAnim("angle");
$("inv-stop").onclick=()=>stopAnim();
// —— 滑块与数字框联动 ——
let invTimer;
function invSoon() { clearTimeout(invTimer); invTimer=setTimeout(refreshBase,120); }
function linkPair(range, num, onChange) {
  $(range).addEventListener("input",()=>{ $(num).value=$(range).value; onChange(); });
  $(num).addEventListener("input",()=>{ if ($(num).validity.valid && $(num).value!=="") $(range).value=Math.min(+$(range).max,$(num).valueAsNumber); onChange(); });
}
linkPair("inv-angle","inv-angle-num",()=>{ stopAnim(false); drawInv(); invSoon(); });
linkPair("inv-load-range","inv-load",()=>{ stopAnim(false); if ($("inv-action-on").checked && !inv.actionCase) actionCaseNow(); drawInv(); invSoon(); });
$("inv-targets").oninput=()=>{
  invChanged();
  try { inv.targets=readText(); inv.textError=null; refreshBase(); }
  catch(e) { inv.textError=e.message; status(e.message,"error"); }
};
for (const id of ["inv-specimen","inv-gravity"]) $(id).addEventListener("change",()=>{ stopAnim(false); invChanged(); refreshBase(); });
$("inv-mass").addEventListener("input",invChanged);
// 打开调性目标或拖调性滑块时，记下当时的挂重和角度作为这个目标的条件
function actionCaseNow() {
  const g=invLoad();
  inv.actionCase = g ? {load_g:g,angle_deg:invAngle()} : null;
  if (!g && $("inv-action-on").checked) status("调性目标需要先填挂重。","error");
}
$("inv-action-on").addEventListener("change",()=>{ actionCaseNow(); invChanged(); refreshBase(); });
$("inv-action-target").addEventListener("input",()=>{ if ($("inv-action-on").checked) actionCaseNow(); invChanged(); });
$("inv-vars").addEventListener("input",invChanged);
$("inv-vars").addEventListener("change",invChanged);
showPage(location.hash.slice(1),false);
const finishDefaults = {hoodMode:"manual",hoodBore:18.2,boreTol:0.05,shaftOD:18,shaftTol:0.05,hoodDensity:2.7,paint:"#25443f",trim:"#bc743e",grip:"cork",gripMass:0,hoodMass:0,gripDiameter:23,gripLength:135,hoodLength:28,hoodDiameter:23};
function loadFinish() {
  const values = {...finishDefaults,...current.finish};
  for (const key of Object.keys(finishDefaults)) {
    const input = $(key);
    if (!input) continue;      // colours moved to the appearance tab
    input.value = values[key];
    input.oninput = () => {
      if (!input.checkValidity() || !input.value) {
        $("fitnote").textContent = "请检查尺寸范围，预览保留上次有效值。";
        return;
      }
      current.finish = {...finishDefaults,...current.finish,
        [key]:input.type==="number" ? input.valueAsNumber : input.value};
      edited();
    };
  }
  drawFinish();
}
function drawFinish() {
  const a = {...finishDefaults,...current.finish}, d = current.design;
  const L = d.length_mm;
  const root = $("rodview") ? svg("rodview",202,"整竿侧视与握把局部") : null;
  if (!(L>0)) return;
  const parts = d.parts.flatMap(p=>p.positions_mm.map(x=>({x,...current.catalog.parts[p.id]})));
  const seats = parts.filter(p=>p.kind==="seat");
  const halfSeat=s=>(s.seat_length_mm??100)/2;
  const start = seats.length ? Math.min(...seats.map(s=>s.x-halfSeat(s))) : L;
  const grip = a.grip==="none" ? 0 : a.gripLength;
  const warnings = [];
  if (grip>start) warnings.push("后握与轮座重叠或超出竿长");
  if (seats.some(s=>s.x<halfSeat(s) || s.x+halfSeat(s)+a.hoodLength>L)) warnings.push("轮座或轮帽越界");
  if (seats.some(s=>a.hoodDiameter<=s.bore_mm)) warnings.push("轮帽外径未超过轮座内径");
  const smooth = seats.length && a.hoodMode!=="manual";
  $("sleeveFields").hidden = !smooth;
  $("sleeveInfo").textContent = "";
  if (smooth) {
    const wall=(a.hoodDiameter-a.hoodBore-a.boreTol)/2;
    const gap=a.hoodBore-a.shaftOD, tol=a.boreTol+a.shaftTol;
    const volume=Math.PI*(a.hoodDiameter**2-a.hoodBore**2)*a.hoodLength/4000;
    if (wall<=1e-10) warnings.push("轮帽最小壁厚必须大于零");
    if (gap-tol<=1e-10) warnings.push("轮帽与配合轴未保证正间隙");
    $("sleeveInfo").textContent = `最小壁厚 ${wall.toFixed(3)} mm · 直径间隙 ${(gap-tol).toFixed(3)} 至 ${(gap+tol).toFixed(3)} mm` +
      (a.hoodMode==="density" && wall>0 ? ` · 每个轮帽约 ${(volume*a.hoodDensity).toFixed(2)} g` : "");
  }
  $("fitnote").textContent = warnings.join(" · ");
  for(const key of ["hoodLength","hoodDiameter","hoodMode"]) $(key).disabled = !seats.length;
  $("hoodMass").disabled = !seats.length || a.hoodMode==="density";
  $("hoodDensity").disabled = a.hoodMode!=="density";
  if (!root) return;
  const defs = svgNode(root,"defs");
  for (const [key,color] of Object.entries({metal:"#626d74",shaft:a.paint,handle:{cork:"#c69763",eva:"#232829",wrap:"#484531",none:"#fff"}[a.grip]})) {
    const gradient=svgNode(defs,"linearGradient",{id:"finish-"+key,x2:"0%",y2:"100%"});
    for(const [offset,c,alpha] of [[0,color,1],[.25,color,.68],[.52,color,1],[1,"#14191e",1]])
      svgNode(gradient,"stop",{offset,"stop-color":c,"stop-opacity":alpha});
  }
  const detail = Math.min(L,Math.max(360,grip+30,...seats.map(s=>s.x+halfSeat(s)+a.hoodLength+45)));
  for(const [span,y,label] of [[L,43,"整竿"],[detail,151,"竿底局部"]]) {
    const scale=610/span, radial=y===43 ? .62 : 1.85;
    const X=x=>25+x*scale;
    svgNode(root,"text",{x:20,y:y-25,"font-size":12,fill:"#455850"},label+"   /   "+span+" mm");
    const box=(x,w,h,fill,r=1)=>svgNode(root,"rect",{x:X(x),width:Math.max(1,w*scale),y:y-h*radial/2,height:h*radial,rx:r,fill});
    const [b,t]=d.mandrel_mm;
    const r=Math.max(2,b*radial/2), end=Math.max(1,(b+(t-b)*span/L)*radial/2);
    svgNode(root,"polygon",{points:`25,${y-r} 635,${y-end} 635,${y+end} 25,${y+r}`,fill:"url(#finish-shaft)"});
    if(grip>0) {
      box(0,grip,a.gripDiameter,"url(#finish-handle)",6);
      if(a.grip!=="eva") for(let x=9;x<grip-3;x+=a.grip==="wrap"?5:12)
        box(x,.65,a.gripDiameter-2,"#0003");
      box(0,5,a.gripDiameter+1,"url(#finish-metal)");
      box(grip-3,3,a.gripDiameter-1,a.trim);
    }
    for(const p of parts) {
      if(p.x>span) continue;
      if(p.kind==="seat") {
        const length=2*halfSeat(p), od=p.seat_od_mm??20, front=p.x+length/2;
        box(front-length,length,od*.95,"url(#finish-metal)",4);
        box(front-.92*length,.73*length,od,"url(#finish-shaft)",5);
        box(front,a.hoodLength,a.hoodDiameter,"url(#finish-metal)",4);
        box(front+1,2,a.hoodDiameter,a.trim);
        box(front-2+a.hoodLength,2,a.hoodDiameter,a.trim);
      } else if(["guide","tip"].includes(p.kind)) {
        const h=10+Math.min(25,parseFloat(p.size)||5);
        box(p.x-11,11,7,a.trim);
        svgNode(root,"path",{d:`M${X(p.x-10)} ${y} l${10*scale} ${h} v-${h}`,fill:"none",stroke:"#343c44","stroke-width":1.6});
        svgNode(root,"ellipse",{cx:X(p.x),cy:y+h,rx:2,ry:h*.28,stroke:"#394148",fill:"none","stroke-width":2});
      }
    }
  }
}

load(startMode);
