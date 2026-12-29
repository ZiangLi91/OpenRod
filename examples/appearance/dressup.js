// OpenRod 外观搭配室：像换装一样给鱼竿挑选竿身文字、手把、轮座、轮帽、导环、绑线和涂装。
// 所有部件都按毫米尺寸程序化建模，竿身沿 +X 方向，竿底在 x = 0，导环朝 +Y。
let THREE_URL = "";
const blobURL = (text) => URL.createObjectURL(new Blob([text], { type: "text/javascript" }));
const THREE = await loadThree();


// 打包成单个文件时 three.js 和模型读取器以文本形式内联，这里转成可导入的模块
async function loadThree() {
  const inline = document.getElementById("three-src");
  THREE_URL = inline ? blobURL(inline.textContent) : new URL("./three.module.min.js", import.meta.url).href;
  return import(THREE_URL);
}

let gltfModule = null;
async function gltfLoader() {
  if (!gltfModule) {
    const inline = document.getElementById("gltf-src");
    if (inline) {
      const utils = blobURL(document.getElementById("bgu-src").textContent.replaceAll("./three.module.min.js", THREE_URL));
      gltfModule = await import(blobURL(inline.textContent.replaceAll("./three.module.min.js", THREE_URL).replaceAll("./BufferGeometryUtils.js", utils)));
    } else {
      gltfModule = await import("./GLTFLoader.js");
    }
  }
  return new gltfModule.GLTFLoader();
}

const $ = (id) => document.getElementById(id);
const TAU = Math.PI * 2;

/* ---------------------------------------------------------------- 衣橱目录 */

const METALS = [
  { n: "枪黑", c: "#3a3e44", tags: ["酷黑"] },
  { n: "亮银", c: "#d5dadd", tags: ["清爽"] },
  { n: "香槟金", c: "#d6ae66", tags: ["轻奢"] },
  { n: "赤红", c: "#c1222e", tags: ["竞技"] },
  { n: "冰蓝", c: "#4f9fd2", tags: ["清爽"] },
  { n: "钛彩", c: "#7f6bd8", iri: true, tags: ["潮流"] },
];

const CATALOG = {
  text: {
    label: "竿身文字",
    view: "text",
    wide: true,
    items: [
      { id: "clean", name: "极简字标", desc: "粗体大写，干净利落", tags: ["清爽"],
        variants: [{ n: "白", c: "#f3f3f0" }, { n: "银灰", c: "#b8c0c4" }, { n: "香槟金", c: "#dcb871", tags: ["轻奢"] }, { n: "赤红", c: "#d8323f", tags: ["竞技"] }, { n: "墨黑", c: "#1c2125" }] },
      { id: "serif", name: "金色衬线", desc: "斜体衬线加细线框", tags: ["复古", "轻奢"],
        variants: [{ n: "金", c: "#d9b56c" }, { n: "银", c: "#d8dde0" }, { n: "玫瑰金", c: "#e0a28b" }] },
      { id: "sport", name: "竞技斜体", desc: "加粗斜体配速度条", tags: ["竞技"],
        variants: [{ n: "红白", c: "#ffffff", c2: "#d8232f" }, { n: "荧光黄", c: "#f2f24a", c2: "#f2f24a", tags: ["潮流"] }, { n: "蓝白", c: "#ffffff", c2: "#2f7fd8" }] },
      { id: "script", name: "手写签名", desc: "签名放大，竿名做小字", tags: ["复古"],
        variants: [{ n: "白", c: "#f4f1ea" }, { n: "金", c: "#d9b56c", tags: ["轻奢"] }] },
      { id: "seal", name: "印章国风", desc: "宋体竿名加朱红印章", tags: ["自然", "复古"],
        variants: [{ n: "白字红印", c: "#f2efe6", c2: "#c62a2a" }, { n: "金字红印", c: "#dbb76e", c2: "#c62a2a" }, { n: "墨字朱印", c: "#1d2227", c2: "#c62a2a" }] },
      { id: "none", name: "素竿", desc: "不印字，只留参数", tags: ["清爽"],
        variants: [{ n: "浅色小字", c: "#c9ced1" }, { n: "深色小字", c: "#30363a" }] },
    ],
  },
  handle: {
    label: "手把",
    view: "handle",
    wide: true,
    items: [
      { id: "splitCork", name: "分体软木", desc: "经典两段式", tags: ["自然"],
        variants: [{ n: "天然软木", tone: "#c9a274", ring: "#2c2f33" }, { n: "碳化软木", tone: "#74503a", ring: "#c9a45e", tags: ["复古"] }] },
      { id: "fullCork", name: "一体软木", desc: "一根到底，握感连贯", tags: ["自然", "复古"],
        variants: [{ n: "天然软木", tone: "#ceaa7c", ring: "#2c2f33" }, { n: "碳化软木", tone: "#74503a", ring: "#c9a45e" }] },
      { id: "splitEva", name: "分体 EVA", desc: "耐脏好打理", tags: ["竞技"],
        variants: [{ n: "黑", c: "#1e2023", ring: "#c1222e", tags: ["酷黑"] }, { n: "灰", c: "#676d72", ring: "#2b2e32" }, { n: "红", c: "#a3222c", ring: "#1f2124" }, { n: "白", c: "#e8e8e4", ring: "#9aa1a6", tags: ["清爽"] }] },
      { id: "torpedo", name: "复古鱼雷", desc: "鼓腹造型配花纹环", tags: ["复古"],
        variants: [{ n: "软木配深纹", tone: "#cfa979", burl: "#5a3a26", ring: "#c9a45e" }, { n: "软木配红环", tone: "#cfa979", burl: "#9b1d26", ring: "#2c2f33" }] },
      { id: "carbon", name: "碳管轻量", desc: "露出碳管，前后小握把", tags: ["竞技", "潮流"],
        variants: [{ n: "黑碳", tint: "#30343a", ring: "#c1222e", tags: ["酷黑"] }, { n: "红碳", tint: "#8a1d27", ring: "#d5dadd" }, { n: "蓝碳", tint: "#22457a", ring: "#d5dadd" }] },
      { id: "wood", name: "实木手把", desc: "温润木纹，铜色饰环", tags: ["自然", "轻奢"],
        variants: [{ n: "胡桃木", c: "#6e472c", ring: "#c9a45e" }, { n: "花梨木", c: "#8c3f27", ring: "#c9a45e" }, { n: "枫木", c: "#d4b285", ring: "#2c2f33", tags: ["清爽"] }] },
    ],
  },
  seat: {
    label: "轮座",
    view: "seat",
    items: [
      { id: "trigger", name: "枪柄标准", desc: "带扳机指托", tags: ["竞技"],
        variants: [{ n: "哑光黑", c: "#222528", tags: ["酷黑"] }, { n: "枪灰", c: "#555b61" }, { n: "珍珠白", c: "#ebebe8", tags: ["清爽"] }] },
      { id: "skeleton", name: "镂空碳框", desc: "侧面开窗露碳纹", tags: ["潮流", "竞技"],
        variants: [{ n: "黑碳", c: "#1f2124", tint: "#33373d" }, { n: "红碳", c: "#1f2124", tint: "#8a1d27" }, { n: "蓝碳", c: "#1f2124", tint: "#22457a" }] },
      { id: "metal", name: "金属切削", desc: "整块铝合金加刻线", tags: ["轻奢"],
        variants: [{ n: "枪色", c: "#4a4f56", metal: true }, { n: "亮银", c: "#cfd4d7", metal: true }, { n: "香槟金", c: "#cda560", metal: true }, { n: "红铝", c: "#a8202b", metal: true, tags: ["竞技"] }] },
      { id: "woodInsert", name: "木芯轮座", desc: "两侧镶实木", tags: ["自然", "复古"],
        variants: [{ n: "胡桃木", c: "#1e2023", wood: "#6e472c" }, { n: "花梨木", c: "#1e2023", wood: "#8c3f27" }, { n: "枫木", c: "#2a2d30", wood: "#d4b285" }] },
      { id: "spinning", name: "直柄纤细", desc: "不带扳机，线条更直", tags: ["清爽"],
        variants: [{ n: "黑", c: "#222528" }, { n: "亮银", c: "#cfd4d7", metal: true }] },
    ],
  },
  hood: {
    label: "轮帽",
    view: "hood",
    items: [
      { id: "short", name: "短帽", desc: "短小精悍", tags: ["竞技"], variants: METALS },
      { id: "knurl", name: "滚花长帽", desc: "防滑滚花纹", tags: ["复古"], variants: METALS },
      { id: "double", name: "双环帽", desc: "两段金属环", tags: ["轻奢"], variants: METALS },
      { id: "cone", name: "锥形帽", desc: "前端收成锥形", tags: ["潮流"], variants: METALS },
    ],
  },
  guides: {
    label: "导环",
    view: "guides",
    items: [
      { id: "k", name: "K 型斜框", desc: "防缠线的斜支架", tags: ["竞技"],
        variants: [{ n: "黑", c: "#25282c", tags: ["酷黑"] }, { n: "亮银", c: "#cfd4d8" }, { n: "金", c: "#d4ad65", tags: ["轻奢"] }, { n: "钛彩", c: "#7f6bd8", iri: true, tags: ["潮流"] }] },
      { id: "light", name: "单脚轻量", desc: "单支脚，轻快", tags: ["清爽"],
        variants: [{ n: "黑", c: "#25282c" }, { n: "亮银", c: "#cfd4d8" }, { n: "金", c: "#d4ad65" }, { n: "钛彩", c: "#7f6bd8", iri: true }] },
      { id: "double", name: "双脚加强", desc: "前后双脚更结实", tags: ["复古"],
        variants: [{ n: "黑", c: "#25282c" }, { n: "亮银", c: "#cfd4d8" }, { n: "金", c: "#d4ad65" }, { n: "钛彩", c: "#7f6bd8", iri: true }] },
    ],
  },
  wraps: {
    label: "绑线",
    view: "guides",
    items: [
      { id: "solid", name: "单色绑线", desc: "一种颜色", tags: [],
        variants: [{ n: "黑", c: "#18191b", tags: ["酷黑"] }, { n: "赤红", c: "#b8202c", tags: ["竞技"] }, { n: "金棕", c: "#9b6a2a", tags: ["复古"] }, { n: "海蓝", c: "#1f4f9a" }, { n: "白", c: "#eeeeea", tags: ["清爽"] }, { n: "墨绿", c: "#1d4a38", tags: ["自然"] }] },
      { id: "trim", name: "镶边绑线", desc: "主色加细边", tags: ["轻奢"],
        variants: [{ n: "黑镶金", c: "#18191b", c2: "#d6ae66" }, { n: "黑镶红", c: "#18191b", c2: "#c1222e", tags: ["竞技"] }, { n: "蓝镶银", c: "#1f4f9a", c2: "#d5dadd" }, { n: "白镶黑", c: "#eeeeea", c2: "#18191b" }] },
      { id: "metallic", name: "金属线", desc: "闪亮金属丝", tags: ["轻奢", "潮流"],
        variants: [{ n: "金", c: "#d2a957" }, { n: "银", c: "#c9ced2" }, { n: "玫瑰金", c: "#d79a84" }] },
      { id: "clear", name: "透明绑线", desc: "几乎看不见", tags: ["清爽"],
        variants: [{ n: "透明", c: "#ffffff" }] },
    ],
  },
  blank: {
    label: "涂装",
    view: "rod",
    wide: true,
    items: [
      { id: "matte", name: "哑光", desc: "低调不反光", tags: ["酷黑"],
        variants: [{ n: "黑", c: "#1f2226" }, { n: "深灰", c: "#3c4246" }, { n: "军绿", c: "#3c4936", tags: ["自然"] }, { n: "雪白", c: "#e6e6e2", tags: ["清爽"] }] },
      { id: "gloss", name: "亮面", desc: "镜面清漆", tags: ["轻奢"],
        variants: [{ n: "深海蓝", c: "#16335c" }, { n: "酒红", c: "#5c1320" }, { n: "墨绿", c: "#173d35", tags: ["自然"] }, { n: "亮黑", c: "#121315", tags: ["酷黑"] }] },
      { id: "carbon", name: "透明碳纹", desc: "看得见编织碳布", tags: ["潮流", "竞技"],
        variants: [{ n: "黑碳", c: "#2d3136" }, { n: "铁灰碳", c: "#545b62" }] },
      { id: "fade", name: "渐变", desc: "从竿底渐变到竿梢", tags: ["潮流"],
        variants: [{ n: "红到黑", c: "#9e1c28", c2: "#17181b", tags: ["竞技"] }, { n: "蓝到白", c: "#1d4f96", c2: "#e9ecee", tags: ["清爽"] }, { n: "金到黑", c: "#a7803f", c2: "#17181b", tags: ["轻奢"] }] },
    ],
  },
};

const SLOTS = Object.keys(CATALOG);

const OUTFITS = [
  { name: "赤焰竞技", desc: "黑红配色，比赛气场", set: { text: ["sport", 0], handle: ["splitEva", 0], seat: ["trigger", 0], hood: ["short", 3], guides: ["k", 0], wraps: ["trim", 1], blank: ["matte", 0] } },
  { name: "墨金复古", desc: "鱼雷软木配金色点缀", set: { text: ["serif", 0], handle: ["torpedo", 0], seat: ["woodInsert", 0], hood: ["knurl", 2], guides: ["k", 2], wraps: ["metallic", 0], blank: ["gloss", 3] } },
  { name: "深海", desc: "蓝色亮面，清凉利落", set: { text: ["clean", 0], handle: ["carbon", 2], seat: ["metal", 1], hood: ["double", 4], guides: ["light", 1], wraps: ["trim", 2], blank: ["gloss", 0] } },
  { name: "竹影", desc: "墨绿竿身配枫木和印章", set: { text: ["seal", 1], handle: ["wood", 2], seat: ["woodInsert", 2], hood: ["cone", 2], guides: ["double", 0], wraps: ["solid", 5], blank: ["gloss", 2] } },
  { name: "雪山", desc: "通体白色，清爽干净", set: { text: ["clean", 4], handle: ["splitEva", 3], seat: ["trigger", 2], hood: ["short", 1], guides: ["light", 1], wraps: ["trim", 3], blank: ["matte", 3] } },
  { name: "钛彩夜行", desc: "碳纹加钛彩金属", set: { text: ["sport", 1], handle: ["carbon", 0], seat: ["skeleton", 0], hood: ["knurl", 5], guides: ["k", 3], wraps: ["metallic", 1], blank: ["carbon", 0] } },
];

const DEFAULT = {
  words: { name: "OPENROD", spec: "C-662ML  ·  7–21 g  ·  8–16 lb", sign: "Li" },
  ...fromOutfit(OUTFITS[0]),
};

function fromOutfit(o) {
  return Object.fromEntries(Object.entries(o.set).map(([slot, [item, v]]) => [slot, { item, v }]));
}

function itemOf(state, slot) {
  const sel = state[slot];
  const item = CATALOG[slot].items.find((i) => i.id === sel.item) || CATALOG[slot].items[0];
  const variant = item.variants[Math.min(sel.v, item.variants.length - 1)] || item.variants[0];
  return { item, variant };
}

function sanitize(raw) {
  const s = structuredClone(DEFAULT);
  if (!raw || typeof raw !== "object") return s;
  for (const slot of SLOTS) {
    const sel = raw[slot];
    const item = sel && CATALOG[slot].items.find((i) => i.id === sel.item);
    if (item) s[slot] = { item: item.id, v: Number.isInteger(sel.v) && sel.v >= 0 && sel.v < item.variants.length ? sel.v : 0 };
  }
  if (raw.words && typeof raw.words === "object") {
    for (const [k, max] of Object.entries({ name: 18, spec: 40, sign: 16 })) {
      if (typeof raw.words[k] === "string") s.words[k] = raw.words[k].slice(0, max);
    }
  }
  return s;
}

/* ---------------------------------------------------------------- 纹理 */

const texCache = new Map();
function canvasTex(key, w, h, paint, { repeat = true, color = true } = {}) {
  if (!texCache.has(key)) {
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    paint(c.getContext("2d"), w, h);
    const t = new THREE.CanvasTexture(c);
    if (color) t.colorSpace = THREE.SRGBColorSpace;
    if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = 8;
    texCache.set(key, t);
  }
  return texCache.get(key);
}

function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

function shade(hex, k) {
  const c = new THREE.Color(hex);
  const hsl = {};
  c.getHSL(hsl);
  c.setHSL(hsl.h, hsl.s, Math.max(0, Math.min(1, hsl.l + k)));
  return "#" + c.getHexString();
}

const corkTex = (tone) => canvasTex("cork" + tone, 512, 512, (g, w, h) => {
  const r = rng(7);
  g.fillStyle = tone;
  g.fillRect(0, 0, w, h);
  for (let i = 0; i < 2600; i++) {
    const x = r() * w, y = r() * h, s = 1 + r() * r() * 9;
    g.fillStyle = r() < 0.62 ? shade(tone, -0.12 - r() * 0.18) + "cc" : shade(tone, 0.08 + r() * 0.08) + "aa";
    g.beginPath();
    g.ellipse(x, y, s, s * (0.5 + r() * 0.7), r() * 3, 0, TAU);
    g.fill();
  }
});

const burlTex = (tone) => canvasTex("burl" + tone, 512, 512, (g, w, h) => {
  const r = rng(11);
  g.fillStyle = shade(tone, 0.12);
  g.fillRect(0, 0, w, h);
  for (let i = 0; i < 900; i++) {
    const x = r() * w, y = r() * h, s = 4 + r() * 18;
    g.fillStyle = (r() < 0.5 ? tone : shade(tone, -0.12)) + "dd";
    g.beginPath();
    g.ellipse(x, y, s, s * 0.6, r() * 3, 0, TAU);
    g.fill();
  }
});

const evaTex = () => canvasTex("eva", 256, 256, (g, w, h) => {
  const r = rng(3);
  const img = g.createImageData(w, h);
  for (let i = 0; i < img.data.length; i += 4) {
    const v = 200 + r() * 55;
    img.data[i] = img.data[i + 1] = img.data[i + 2] = v;
    img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
});

const carbonTex = () => canvasTex("carbon", 256, 256, (g, w, h) => {
  const n = 8, s = w / n;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    const horiz = (i + j) % 4 < 2;
    const grad = horiz ? g.createLinearGradient(0, j * s, 0, j * s + s) : g.createLinearGradient(i * s, 0, i * s + s, 0);
    grad.addColorStop(0, "#5a5a5a");
    grad.addColorStop(0.5, "#d8d8d8");
    grad.addColorStop(1, "#5a5a5a");
    g.fillStyle = grad;
    g.fillRect(i * s, j * s, s, s);
  }
});

const woodTex = (c) => canvasTex("wood" + c, 1024, 256, (g, w, h) => {
  const r = rng(5);
  g.fillStyle = c;
  g.fillRect(0, 0, w, h);
  for (let k = 0; k < 70; k++) {
    const y0 = r() * h, amp = 3 + r() * 8, f = 0.004 + r() * 0.01, ph = r() * 9;
    g.strokeStyle = shade(c, -0.08 - r() * 0.12) + "99";
    g.lineWidth = 0.6 + r() * 2.4;
    g.beginPath();
    for (let x = 0; x <= w; x += 8) g.lineTo(x, y0 + Math.sin(x * f + ph) * amp);
    g.stroke();
  }
});

const knurlTex = () => canvasTex("knurl", 128, 128, (g, w, h) => {
  g.fillStyle = "#808080";
  g.fillRect(0, 0, w, h);
  g.strokeStyle = "#ffffff";
  g.lineWidth = 3;
  for (let i = -w; i < w * 2; i += 16) {
    g.beginPath(); g.moveTo(i, 0); g.lineTo(i + h, h); g.stroke();
    g.beginPath(); g.moveTo(i + h, 0); g.lineTo(i, h); g.stroke();
  }
}, { color: false });

const fadeTex = (a, b) => canvasTex("fade" + a + b, 1024, 4, (g, w, h) => {
  const grad = g.createLinearGradient(0, 0, w, 0);
  grad.addColorStop(0, a);
  grad.addColorStop(0.22, a);
  grad.addColorStop(0.62, b);
  grad.addColorStop(1, b);
  g.fillStyle = grad;
  g.fillRect(0, 0, w, h);
}, { repeat: false });

function fit(tex, along, around) {
  const t = tex.clone();
  t.repeat.set(along, around);
  t.needsUpdate = true;
  return t;
}

/* ---------------------------------------------------------------- 材质 */

function paint(color, { rough = 0.45, coat = 0.5 } = {}) {
  return new THREE.MeshPhysicalMaterial({ color, roughness: rough, metalness: 0, clearcoat: coat, clearcoatRoughness: 0.18 });
}

function metal(v, rough = 0.28) {
  const m = new THREE.MeshPhysicalMaterial({ color: v.c, metalness: 1, roughness: rough, clearcoat: 0.3 });
  if (v.iri) {
    m.color.set("#c9c4d6");
    m.iridescence = 1;
    m.iridescenceIOR = 1.9;
    m.iridescenceThicknessRange = [180, 760];
    m.roughness = 0.22;
  }
  return m;
}

function corkMat(tone, L, r, burl = false) {
  return new THREE.MeshStandardMaterial({ map: fit(burl ? burlTex(tone) : corkTex(tone), L / 34, (TAU * r) / 34), roughness: 0.92 });
}

function evaMat(color, L, r) {
  return new THREE.MeshStandardMaterial({ color, map: fit(evaTex(), L / 10, (TAU * r) / 10), roughness: 0.86 });
}

function carbonMat(tint, L, r, gloss = 0.32) {
  return new THREE.MeshPhysicalMaterial({ color: shade(tint, 0.25), map: fit(carbonTex(), L / 7, Math.round((TAU * r) / 7)), metalness: 0.25, roughness: gloss, clearcoat: 1, clearcoatRoughness: 0.08 });
}

function woodMat(c, L, r) {
  return new THREE.MeshPhysicalMaterial({ map: fit(woodTex(c), L / 140, Math.max(1, Math.round((TAU * r) / 40))), roughness: 0.42, clearcoat: 0.8, clearcoatRoughness: 0.12 });
}

/* ---------------------------------------------------------------- 几何 */

const BLANK = [[0, 6.2], [400, 5.6], [746, 4.6], [1000, 3.9], [1300, 2.9], [1600, 2.0], [1900, 1.15], [2000, 0.9]];
const GUIDES = [[746, 8.2, 12.4], [960, 6.4, 10], [1137, 5.1, 8.4], [1291, 4.1, 6.9], [1428, 3.7, 6], [1557, 3.5, 5.6], [1681, 3.4, 5.2], [1797, 3.3, 4.9], [1903, 3.2, 4.7], [1998, 2.9, 3.4]];
const TEXT_ZONE = [434, 744];
const DECO_WRAP = [414, 426];

function profR(pts, x) {
  for (let i = 1; i < pts.length; i++) {
    const [x0, r0] = pts[i - 1], [x1, r1] = pts[i];
    if (x <= x1 && x1 > x0) return r0 + ((r1 - r0) * (x - x0)) / (x1 - x0);
  }
  return pts[pts.length - 1][1];
}
const blankR = (x) => profR(BLANK, Math.max(0, Math.min(2000, x)));

function lathe(pts, { seg = 72, phiStart = 0, phiLength = TAU } = {}) {
  const g = new THREE.LatheGeometry(pts.map(([x, r]) => new THREE.Vector2(Math.max(r, 1e-4), x)), seg, phiStart, phiLength);
  g.rotateZ(-Math.PI / 2);
  const p = g.attributes.position, uv = g.attributes.uv;
  const x0 = pts[0][0], L = pts[pts.length - 1][0] - x0 || 1;
  for (let i = 0; i < p.count; i++) uv.setXY(i, (p.getX(i) - x0) / L, uv.getX(i));
  uv.needsUpdate = true;
  return g;
}

// 截取一段轮廓做成没有端面的套筒（饰环、窗口、绑线都用它）
function sleeve(pts, a, b, dr, step = 3) {
  const out = [];
  for (let x = a; x < b; x += step) out.push([x, profR(pts, x) + dr]);
  out.push([b, profR(pts, b) + dr]);
  return out;
}

const band = (a, b, r) => [[a, 0], [a, r], [b, r], [b, 0]];

function strut(a, b, rad, mat) {
  const dir = new THREE.Vector3().subVectors(b, a);
  const m = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad, dir.length(), 10), mat);
  m.position.copy(a).addScaledVector(dir, 0.5);
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
  return m;
}

/* ---------------------------------------------------------------- 竿身文字 */

const PX = 12; // 每毫米像素

function paintWords(g, W, H, item, v, words) {
  const mid = H / 2;
  const name = words.name.trim() || "OPENROD";
  const spec = words.spec.trim();
  const sign = words.sign.trim();
  g.textBaseline = "middle";
  g.fillStyle = v.c;
  const font = (w, s, fam) => `${w} ${s * PX}px ${fam}`;
  const sans = '"Helvetica Neue",Arial,"PingFang SC","Microsoft YaHei",sans-serif';
  const serif = 'Georgia,"Times New Roman","Songti SC","STSong","Noto Serif CJK SC",serif';
  const script = '"Snell Roundhand","Brush Script MT","Segoe Script","Kaiti SC","STKaiti",cursive';
  let x = 14 * PX;
  const spaced = (text, sp) => {
    for (const ch of text) {
      g.fillText(ch, x, mid);
      x += g.measureText(ch).width + sp * PX;
    }
  };
  if (item.custom) {
    const img = CUSTOM.get(item.id)?.image;
    if (img) {
      const f = CUSTOM.get(item.id).rec.fit;
      const h = 8 * PX * f.size, w = (h * img.width) / img.height;
      g.drawImage(img, x + f.dx * PX, mid - h / 2 - f.dy * PX, w, h);
      x += w + f.dx * PX + 8 * PX;
    }
    g.font = font(500, 2.3, sans);
    spaced(spec, 0.25);
  } else if (item.id === "clean") {
    g.font = font(900, 5.2, sans);
    spaced(name.toUpperCase(), 0.9);
    x += 6 * PX;
    g.fillRect(x, mid - 0.15 * PX, 18 * PX, 0.3 * PX);
    x += 24 * PX;
    g.font = font(500, 2.3, sans);
    spaced(spec, 0.25);
    if (sign) {
      x += 10 * PX;
      g.font = font("italic 600", 2.4, sans);
      g.fillText(sign, x, mid);
    }
  } else if (item.id === "serif") {
    g.fillRect(x, mid - 3.6 * PX, 34 * PX, 0.18 * PX);
    g.fillRect(x, mid + 3.4 * PX, 34 * PX, 0.18 * PX);
    g.font = font("italic 700", 2.0, serif);
    g.fillText("— Handcrafted —", x + 2 * PX, mid - 1.6 * PX);
    g.font = font("italic 700", 2.6, serif);
    g.fillText(sign ? "by " + sign : "", x + 2 * PX, mid + 1.6 * PX);
    x += 42 * PX;
    g.font = font("italic 700", 6.2, serif);
    spaced(name, 0.4);
    x += 8 * PX;
    g.fillRect(x, mid - 3.6 * PX, 0.18 * PX, 7.2 * PX);
    x += 4 * PX;
    g.font = font("400", 2.4, serif);
    spaced(spec, 0.2);
  } else if (item.id === "sport") {
    g.fillStyle = v.c2;
    for (let i = 0; i < 3; i++) {
      const bx = x + i * 3.2 * PX;
      g.beginPath();
      g.moveTo(bx + 2.2 * PX, mid - 3.2 * PX);
      g.lineTo(bx + 3.6 * PX, mid - 3.2 * PX);
      g.lineTo(bx + 1.4 * PX, mid + 3.2 * PX);
      g.lineTo(bx, mid + 3.2 * PX);
      g.fill();
    }
    x += 14 * PX;
    g.fillStyle = v.c;
    g.save();
    g.font = font("italic 900", 6.4, sans);
    g.fillText(name.toUpperCase(), x, mid);
    x += g.measureText(name.toUpperCase()).width + 6 * PX;
    g.restore();
    g.fillStyle = v.c2;
    g.fillRect(x, mid + 1.6 * PX, 26 * PX, 0.7 * PX);
    g.fillStyle = v.c;
    g.font = font("italic 700", 2.4, sans);
    g.fillText(spec, x, mid - 1.2 * PX);
    x += Math.max(26 * PX, g.measureText(spec).width) + 8 * PX;
    if (sign) {
      g.font = font("italic 800", 2.6, sans);
      g.fillText("#" + sign.toUpperCase(), x, mid);
    }
  } else if (item.id === "script") {
    g.font = font("400", 7.4, script);
    g.fillText(sign || name, x, mid + 0.4 * PX);
    x += g.measureText(sign || name).width + 6 * PX;
    g.fillRect(x, mid, 10 * PX, 0.18 * PX);
    x += 13 * PX;
    g.font = font(700, 2.6, sans);
    spaced(name.toUpperCase(), 0.8);
    x += 6 * PX;
    g.font = font(400, 2.2, sans);
    spaced(spec, 0.2);
  } else if (item.id === "seal") {
    g.font = font(700, 5.6, serif);
    spaced(name, 1.0);
    x += 4 * PX;
    const s = 6.2 * PX;
    g.fillStyle = v.c2;
    g.fillRect(x, mid - s / 2, s, s);
    g.fillStyle = "#f6efe3";
    g.font = font(700, 3.6, serif);
    g.textAlign = "center";
    g.fillText((sign || "竿").slice(0, 1), x + s / 2, mid + 0.2 * PX);
    g.textAlign = "left";
    x += s + 8 * PX;
    g.fillStyle = v.c;
    g.font = font(400, 2.3, serif);
    spaced(spec, 0.2);
  } else {
    x += 30 * PX;
    g.font = font(500, 2.1, sans);
    spaced(spec, 0.3);
  }
}

function wordsTexture(item, v, words, circumference) {
  const W = Math.round((TEXT_ZONE[1] - TEXT_ZONE[0]) * PX);
  const H = Math.round(circumference * PX);
  const c = document.createElement("canvas");
  c.width = W;
  c.height = H;
  const g = c.getContext("2d");
  // 画布横向对应竿身长度方向；上下翻转，让文字在竿身朝外的一面正着读
  g.translate(0, H);
  g.scale(1, -1);
  paintWords(g, W, H, item, v, words);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

/* ---------------------------------------------------------------- 搭建整竿 */

function addMesh(group, geo, mat, slot) {
  const m = new THREE.Mesh(geo, mat);
  m.userData.slot = slot;
  group.add(m);
  return m;
}

function buildBlank(g, s) {
  const { item, variant: v } = itemOf(s, "blank");
  const pts = [];
  for (let x = 0; x <= 2000; x += 20) pts.push([x, blankR(x)]);
  pts.unshift([0, 0]);
  pts.push([2000, 0]);
  let mat;
  if (item.id === "matte") mat = paint(v.c, { rough: 0.62, coat: 0.15 });
  else if (item.id === "gloss") mat = paint(v.c, { rough: 0.22, coat: 1 });
  else if (item.id === "carbon") mat = carbonMat(v.c, 2000, 4.6, 0.28);
  else mat = new THREE.MeshPhysicalMaterial({ map: fadeTex(v.c, v.c2), roughness: 0.25, clearcoat: 1, clearcoatRoughness: 0.1 });
  addMesh(g, lathe(pts, { seg: 48 }), mat, "blank");
}

function buildWords(g, s) {
  const { item, variant } = itemOf(s, "text");
  const r = blankR((TEXT_ZONE[0] + TEXT_ZONE[1]) / 2) + 0.06;
  const pts = sleeve(BLANK, TEXT_ZONE[0], TEXT_ZONE[1], 0.06, 10);
  const map = wordsTexture(item, variant, s.words, TAU * r);
  const mat = new THREE.MeshPhysicalMaterial({ map, transparent: true, alphaTest: 0.05, roughness: 0.3, clearcoat: 1, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 });
  const m = addMesh(g, lathe(pts, { seg: 96 }), mat, "text");
  m.rotation.x = Math.PI - 0.38; // 文字中心朝向镜头并略微朝上
  m.renderOrder = 2;
}

const GRIPS = {
  splitCork: {
    parts: [
      { pts: [[8, 0], [8, 11.4], [12, 12.6], [30, 13.2], [60, 12.8], [78, 11.8], [82, 9], [82, 0]] },
      { pts: [[150, 0], [150, 8.6], [154, 11.2], [200, 12.8], [244, 12], [250, 10.4], [250, 0]] },
    ],
    rings: [[82, 85.5], [146.5, 150]],
  },
  fullCork: {
    parts: [{ pts: [[8, 0], [8, 11.4], [14, 12.8], [70, 12.4], [120, 10.9], [170, 12.2], [220, 12.9], [244, 12], [250, 10.4], [250, 0]] }],
    rings: [],
  },
  torpedo: {
    parts: [
      { pts: [[8, 0], [8, 11.4], [18, 14], [42, 14.6], [70, 12], [84, 8.6], [84, 0]], burl: [[8, 17], [74, 84]] },
      { pts: [[148, 0], [148, 8.4], [160, 12.4], [205, 14.2], [240, 12.6], [250, 10.4], [250, 0]], burl: [[148, 157], [241, 250]] },
    ],
    rings: [[84, 87.5], [144.5, 148]],
  },
  carbon: {
    parts: [
      { pts: [[8, 0], [8, 11.4], [14, 12.2], [40, 11.8], [52, 8.4], [52, 0]] },
      { pts: [[188, 0], [188, 8.4], [196, 11.2], [238, 11.6], [250, 10.4], [250, 0]] },
    ],
    tube: [52, 188, 7.0],
    rings: [[52, 55], [185, 188]],
  },
};
GRIPS.splitEva = GRIPS.splitCork;
GRIPS.wood = {
  parts: [
    { pts: [[8, 0], [8, 11.4], [12, 12.4], [40, 13.4], [70, 12.6], [80, 11.6], [82, 9], [82, 0]] },
    { pts: [[150, 0], [150, 8.6], [155, 11.6], [205, 13.2], [244, 12.2], [250, 10.4], [250, 0]] },
  ],
  rings: [[82, 85.5], [146.5, 150]],
};

function buildHandle(g, s) {
  const { item, variant: v } = itemOf(s, "handle");
  if (item.custom) return placeCustom(g, "handle", item.id);
  const spec = GRIPS[item.id];
  const ringMat = metal({ c: v.ring }, 0.3);
  // 尾塞
  addMesh(g, lathe([[0, 0], [0, 9.8], [1.6, 11.1], [8, 11.4], [8, 0]]), paint("#17181a", { rough: 0.7, coat: 0 }), "handle");
  addMesh(g, lathe(band(7.2, 8.4, 11.6)), ringMat, "handle");
  for (const part of spec.parts) {
    const L = part.pts.at(-1)[0] - part.pts[0][0];
    const r = 12.5;
    let mat;
    if (item.id === "splitCork" || item.id === "fullCork" || item.id === "torpedo") mat = corkMat(v.tone, L, r);
    else if (item.id === "splitEva") mat = evaMat(v.c, L, r);
    else if (item.id === "carbon") mat = evaMat("#1c1e21", L, r);
    else mat = woodMat(v.c, L, r);
    addMesh(g, lathe(part.pts), mat, "handle");
    for (const [a, b] of part.burl || []) {
      addMesh(g, lathe(sleeve(part.pts, a, b, 0.04, 1)), corkMat(v.burl, b - a, r, true), "handle");
    }
  }
  if (spec.tube) {
    const [a, b, r] = spec.tube;
    addMesh(g, lathe(band(a, b, r)), carbonMat(v.tint, b - a, r), "handle");
  }
  for (const [a, b] of spec.rings) {
    const r = Math.max(blankR(a), spec.tube ? spec.tube[2] : 0) + 1.5;
    addMesh(g, lathe([[a, 0], [a, r - 0.4], [a + 0.4, r], [b - 0.4, r], [b, r - 0.4], [b, 0]]), ringMat, "handle");
  }
}

const SEAT_BODY = [[250, 0], [250, 10.4], [256, 11.8], [272, 12.6], [330, 12.2], [348, 11.2], [355, 10.2], [355, 0]];
const SEAT_SLIM = [[250, 0], [250, 10.4], [255, 10.1], [262, 9.6], [344, 9.6], [352, 10.0], [355, 10.2], [355, 0]];

function buildSeat(g, s) {
  const { item, variant: v } = itemOf(s, "seat");
  if (item.custom) return placeCustom(g, "seat", item.id);
  const body = item.id === "spinning" ? SEAT_SLIM : SEAT_BODY;
  const mat = v.metal ? metal(v, 0.32) : paint(v.c, { rough: 0.5, coat: 0.4 });
  addMesh(g, lathe(body), mat, "seat");
  // 轮脚槽：顶部一条深色嵌槽，前端一个小压片
  const top = 1.5 * Math.PI;
  addMesh(g, lathe(sleeve(body, 280, 344, 0.05, 2), { seg: 12, phiStart: top - 0.36, phiLength: 0.72 }), paint(shade(v.c, -0.14), { rough: 0.75, coat: 0 }), "seat");
  addMesh(g, lathe(sleeve(body, 273, 280, 0.6, 1), { seg: 20, phiStart: top - 0.7, phiLength: 1.4 }), mat, "seat");
  if (item.id !== "spinning") {
    const sh = new THREE.Shape();
    sh.moveTo(254, -8);
    sh.lineTo(284, -8);
    sh.quadraticCurveTo(283, -18, 270, -31);
    sh.quadraticCurveTo(262, -38, 256, -34.5);
    sh.quadraticCurveTo(259, -27, 257, -17);
    sh.lineTo(254, -8);
    const geo = new THREE.ExtrudeGeometry(sh, { depth: 5.4, bevelEnabled: true, bevelThickness: 1.3, bevelSize: 1.2, bevelSegments: 4, curveSegments: 20 });
    geo.translate(0, 0, -2.7);
    addMesh(g, geo, mat, "seat");
  }
  const windows = (m) => {
    for (const phi of [0, Math.PI]) {
      addMesh(g, lathe(sleeve(body, 284, 342, 0.06, 2), { seg: 24, phiStart: phi - 0.55, phiLength: 1.1 }), m, "seat");
    }
  };
  if (item.id === "skeleton") windows(carbonMat(v.tint, 58, 12));
  if (item.id === "woodInsert") windows(woodMat(v.wood, 58, 12));
  if (item.id === "metal") {
    for (const x of [258, 263, 268]) addMesh(g, lathe(sleeve(body, x, x + 1.2, 0.03, 0.6)), paint("#111214", { rough: 0.5, coat: 0 }), "seat");
  }
}

const HOODS = {
  short: { parts: [[[355, 0], [355, 10.6], [357, 11.3], [375, 11.3], [379, 9.6], [384, 7.2], [390, 6.6], [390, 0]]], end: 390 },
  knurl: { parts: [[[355, 0], [355, 10.8], [358, 11.7], [384, 11.7], [388, 9], [394, 7], [400, 6.5], [400, 0]]], end: 400, knurl: [360, 382] },
  double: {
    parts: [
      [[355, 0], [355, 10.8], [357, 11.5], [365, 11.5], [367, 10.4], [367, 0]],
      [[371, 0], [371, 10.6], [373, 11.2], [381, 11.2], [386, 8], [392, 6.6], [392, 0]],
    ],
    gap: [367, 371],
    end: 392,
  },
  cone: { parts: [[[355, 0], [355, 11], [358, 11.6], [364, 11.6], [392, 7.2], [397, 6.6], [397, 0]]], end: 397 },
};

function buildHood(g, s) {
  const { item, variant: v } = itemOf(s, "hood");
  if (item.custom) return placeCustom(g, "hood", item.id);
  const h = HOODS[item.id];
  const mat = metal(v);
  for (const pts of h.parts) addMesh(g, lathe(pts, { seg: 96 }), mat, "hood");
  if (h.gap) addMesh(g, lathe(band(h.gap[0], h.gap[1], 9.4)), paint("#141517", { rough: 0.5 }), "hood");
  if (h.knurl) {
    const [a, b] = h.knurl;
    const km = metal(v, 0.4);
    km.bumpMap = fit(knurlTex(), (b - a) / 2.2, 32);
    km.bumpScale = 3;
    addMesh(g, lathe(sleeve(h.parts[0], a, b, 0.05, 2), { seg: 96 }), km, "hood");
  }
  const e = h.end;
  addMesh(g, lathe([[e, 0], [e, 6.9], [e + 3.4, 6.9], [e + 4.4, 6.2], [e + 4.4, 0]]), mat, "hood");
}

function wrapMats(s) {
  const { item, variant: v } = itemOf(s, "wraps");
  if (item.id === "clear") return { main: new THREE.MeshPhysicalMaterial({ color: "#ffffff", transparent: true, opacity: 0.18, roughness: 0.1, clearcoat: 1 }), trim: null };
  if (item.id === "metallic") return { main: metal({ c: v.c }, 0.35), trim: null };
  return { main: paint(v.c, { rough: 0.38, coat: 1 }), trim: item.id === "trim" ? paint(v.c2, { rough: 0.3, coat: 1 }) : null };
}

function addWrap(g, a, b, mats) {
  addMesh(g, lathe(sleeve(BLANK, a, b, 0.42, 1), { seg: 48 }), mats.main, "wraps");
  if (mats.trim) {
    for (const [p, q] of [[a - 1, a + 0.7], [b - 0.7, b + 1]]) addMesh(g, lathe(sleeve(BLANK, p, q, 0.5, 0.5), { seg: 48 }), mats.trim, "wraps");
  }
}

function buildGuides(g, s) {
  const { item, variant: v } = itemOf(s, "guides");
  const frame = metal(v, 0.3);
  const insert = new THREE.MeshPhysicalMaterial({ color: "#2a2c30", metalness: 0.2, roughness: 0.15, clearcoat: 1 });
  const mats = wrapMats(s);
  addWrap(g, DECO_WRAP[0], DECO_WRAP[1], mats);
  if (item.custom) return placeCustom(g, "guides", item.id, mats);
  GUIDES.forEach(([x, R, H], i) => {
    const top = blankR(x);
    const cy = top + H;
    const t = Math.max(0.42, R * 0.13);
    const sc = Math.max(0.42, R / 8.2);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(R - t, t, 14, 48), frame);
    ring.rotation.y = Math.PI / 2;
    ring.position.set(x, cy, 0);
    const ins = new THREE.Mesh(new THREE.TorusGeometry(R - t * 1.7, t * 0.7, 12, 48), insert);
    ins.rotation.y = Math.PI / 2;
    ins.position.set(x, cy, 0);
    ring.userData.slot = ins.userData.slot = "guides";
    g.add(ring, ins);
    const bottom = new THREE.Vector3(x, cy - R + t * 0.5, 0);
    const leg = Math.max(0.32, 0.55 * sc);
    const foot = (a, b) => {
      const f = new THREE.Mesh(new THREE.BoxGeometry(b - a, 0.3, 2.2 * sc + 0.6), frame);
      f.position.set((a + b) / 2, blankR((a + b) / 2) + 0.1, 0);
      f.userData.slot = "guides";
      g.add(f);
      addWrap(g, a - 1.2, b + 1.2, mats);
    };
    if (i === GUIDES.length - 1) {
      // 顶环：一段套管加一个环
      addMesh(g, lathe(band(x - 9, x, blankR(x) + 0.6)), frame, "guides");
      g.add(strut(new THREE.Vector3(x - 2, top + 0.4, 0), bottom, leg, frame));
      return;
    }
    const footLen = 7 * sc + 2;
    if (item.id === "k") {
      const back = x - 4.5 * sc;
      for (const side of [-1, 1]) {
        const a = new THREE.Vector3(x, cy - (R - t) * Math.cos(0.75), side * (R - t) * Math.sin(0.75));
        g.add(strut(a, new THREE.Vector3(back, top + 0.4, 0), leg, frame));
      }
      g.add(strut(new THREE.Vector3(x, cy + R - t, 0), new THREE.Vector3(back - 1.5 * sc, cy - R * 0.2, 0), leg * 0.8, frame));
      foot(back - footLen, back);
    } else if (item.id === "light") {
      const back = x - 3.5 * sc;
      g.add(strut(bottom, new THREE.Vector3(back, top + 0.4, 0), leg * 1.2, frame));
      foot(back - footLen, back);
    } else {
      for (const dir of [-1, 1]) {
        const end = x + dir * 5 * sc;
        g.add(strut(bottom, new THREE.Vector3(end, top + 0.4, 0), leg, frame));
        foot(dir < 0 ? end - footLen * 0.8 : end, dir < 0 ? end : end + footLen * 0.8);
      }
    }
  });
  g.traverse((o) => { if (o.isMesh && !o.userData.slot) o.userData.slot = "guides"; });
}

/* ---------------------------------------------------------------- 自制零件 */

// 自制零件放在竿上的位置：手把、轮座、轮帽从 base 开始沿 +X 占 len 毫米；导环按第一个导环的总高度缩放
const SLOT_FIT = {
  handle: { base: 0, len: 250 },
  seat: { base: 250, len: 105 },
  hood: { base: 355, len: 40 },
  guides: { height: GUIDES[0][1] + GUIDES[0][2] },
};
const FIT_DEFAULT = { size: 1, dx: 0, dy: 0, rot: 0, flip: false };
const CUSTOM = new Map(); // id -> { rec, template, image }

function oriented(c, footOf = false) {
  const f = c.rec.fit;
  const inner = c.template.clone(true);
  inner.traverse((o) => {
    if (o.isMesh) o.userData.shared = true;
  });
  if (f.flip) inner.rotation.y = Math.PI;
  const pivot = new THREE.Group();
  pivot.rotation.x = (f.rot * Math.PI) / 180;
  pivot.add(inner);
  pivot.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(pivot);
  let foot = null;
  if (footOf) {
    // 导环的脚：贴近底面（最低 15% 高度）的那些顶点的前后范围
    const lim = box.min.y + 0.15 * (box.max.y - box.min.y);
    const v = new THREE.Vector3();
    foot = [Infinity, -Infinity];
    pivot.traverse((o) => {
      if (!o.isMesh) return;
      const pos = o.geometry.attributes.position;
      for (let i = 0; i < pos.count; i++) {
        v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld);
        if (v.y <= lim) {
          foot[0] = Math.min(foot[0], v.x);
          foot[1] = Math.max(foot[1], v.x);
        }
      }
    });
    if (!(foot[1] >= foot[0])) foot = [box.min.x, box.max.x];
  }
  return { pivot, box, foot };
}

function placeCustom(g, slot, id, mats) {
  const c = CUSTOM.get(id);
  if (!c?.template) return;
  const f = c.rec.fit;
  const tag = (o) => {
    o.traverse((m) => {
      if (m.isMesh) m.userData.slot = slot;
    });
    g.add(o);
  };
  if (slot !== "guides") {
    const { pivot, box } = oriented(c);
    const { base, len } = SLOT_FIT[slot];
    const halfZ = (box.max.z - box.min.z) / 2, midZ = (box.max.z + box.min.z) / 2;
    // 模型按提示词把竿身轴线放在原点时直接用原点；否则用「顶面往下半个宽度」估计轴线（扳机朝下不会带偏）
    const followsAxis = box.min.y < 0 && box.max.y > 0 && Math.abs(midZ) < 0.15 * halfZ;
    const axisY = followsAxis ? 0 : box.max.y - halfZ;
    pivot.position.set(-box.min.x, -axisY, followsAxis ? 0 : -midZ);
    const wrap = new THREE.Group();
    wrap.add(pivot);
    wrap.scale.setScalar((len * f.size) / Math.max(1e-6, box.max.x - box.min.x));
    wrap.position.set(base + f.dx, f.dy, 0);
    tag(wrap);
    return;
  }
  const { pivot: proto, box, foot } = oriented(c, true);
  const cx = box.min.x <= 0 && box.max.x >= 0 ? 0 : (box.min.x + box.max.x) / 2;
  const s0 = (SLOT_FIT.guides.height * f.size) / Math.max(1e-6, box.max.y - box.min.y);
  GUIDES.forEach(([x, R, H], i) => {
    const k = s0 * ((R + H) / SLOT_FIT.guides.height);
    const pivot = i ? oriented(c).pivot : proto;
    pivot.position.set(-cx, -box.min.y, -(box.max.z + box.min.z) / 2);
    const wrap = new THREE.Group();
    wrap.add(pivot);
    wrap.scale.setScalar(k);
    const gx = x + f.dx * (k / s0);
    wrap.position.set(gx, blankR(gx) - 0.15 + f.dy, 0);
    tag(wrap);
    if (i < GUIDES.length - 1) {
      let a = gx + (foot[0] - cx) * k, b = gx + (foot[1] - cx) * k;
      const cap = 30 * (k / s0) * f.size;
      if (b - a > cap) a = b - cap;
      addWrap(g, a - 0.8, b + 0.8, mats);
    }
  });
}

function buildRod(s) {
  const g = new THREE.Group();
  buildBlank(g, s);
  buildWords(g, s);
  buildHandle(g, s);
  buildSeat(g, s);
  buildHood(g, s);
  buildGuides(g, s);
  return g;
}

function dispose(obj) {
  obj.traverse((o) => {
    if (!o.isMesh || o.userData.shared) return;
    o.geometry.dispose();
    for (const m of [o.material].flat()) {
      for (const k of ["map", "bumpMap"]) if (m[k] && ![...texCache.values()].includes(m[k])) m[k].dispose();
      m.dispose();
    }
  });
}

/* ---------------------------------------------------------------- 渲染器与镜头 */

const canvas = $("scene");
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
} catch (e) {
  $("loading").textContent = "这个浏览器打不开 3D 预览，请换用新版 Chrome、Edge 或 Safari。";
  throw e;
}
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const scene = new THREE.Scene();
scene.environment = studioEnvironment();
const key = new THREE.DirectionalLight("#ffffff", 1.4);
key.position.set(-300, 900, 700);
scene.add(key, new THREE.HemisphereLight("#ffffff", "#c9d2d2", 0.5));

function studioEnvironment() {
  const env = new THREE.Scene();
  const room = new THREE.Mesh(new THREE.BoxGeometry(10, 10, 10), new THREE.MeshBasicMaterial({ color: "#7d8484", side: THREE.BackSide }));
  env.add(room);
  const light = (w, h, pos, rot, k) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(k, k, k) }));
    m.position.set(...pos);
    m.rotation.set(...rot);
    env.add(m);
  };
  light(8, 2.2, [0, 4.9, 0], [Math.PI / 2, 0, 0], 6);
  light(2, 6, [-4.9, 1, 0], [0, Math.PI / 2, 0], 3);
  light(2, 6, [4.9, 1, 1], [0, -Math.PI / 2, 0], 2.2);
  light(6, 1.2, [0, 1.5, 4.9], [0, Math.PI, 0], 2.6);
  light(5, 1, [0, -1, -4.9], [0, 0, 0], 1.2);
  const pm = new THREE.PMREMGenerator(renderer);
  const tex = pm.fromScene(env, 0.03).texture;
  pm.dispose();
  return tex;
}

const camera = new THREE.PerspectiveCamera(30, 1, 1, 20000);
const VIEWS = {
  rod: { label: "整竿", target: [880, 0, 0], dist: 2500, theta: -0.42, phi: 1.12 },
  handle: { label: "手把", target: [215, -4, 0], dist: 860, theta: -0.5, phi: 1.12 },
  seat: { label: "轮座", target: [318, -6, 0], dist: 320, theta: -0.45, phi: 1.2 },
  hood: { label: "轮帽", target: [385, 0, 0], dist: 200, theta: -0.4, phi: 1.12 },
  text: { label: "竿身文字", target: [560, 0, 0], dist: 430, theta: -0.25, phi: 1.3 },
  guides: { label: "导环", target: [742, 7, 0], dist: 170, theta: -0.7, phi: 1.12 },
};
const orbit = { target: new THREE.Vector3(), dist: 500, theta: 0, phi: 1.2 };
let tween = null;
let needsRender = true;
let spinning = false;
let labActive = false, labModel = null, labRequest = null, previousView = null;
const labFill = new THREE.DirectionalLight(0xf2f6ff, 1.1);
labFill.position.set(0, 2, -6);

function setOrbit(o) {
  orbit.target.set(...o.target);
  orbit.dist = o.dist;
  orbit.theta = o.theta;
  orbit.phi = o.phi;
}

function goView(name, animate = true) {
  const v = labActive ? labView(name) : VIEWS[name];
  if (labActive) animate = false; // 跨面旋转会让镜头穿过竿身
  currentView = name;
  renderViews();
  if (!animate) {
    tween = null;
    setOrbit(v);
    needsRender = true;
    return;
  }
  tween = { from: { target: orbit.target.toArray(), dist: orbit.dist, theta: orbit.theta, phi: orbit.phi }, to: v, t0: performance.now() };
}

function applyOrbit(cam, o) {
  const sp = Math.sin(o.phi);
  cam.position.set(o.target.x + o.dist * sp * Math.sin(o.theta), o.target.y + o.dist * Math.cos(o.phi), o.target.z + o.dist * sp * Math.cos(o.theta));
  cam.lookAt(o.target);
}

function resize() {
  const r = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false);
  const lastDist = labActive && LAB_VIEWS[currentView] ? labView(currentView).dist : 0;
  camera.aspect = Math.max(1, r.width) / Math.max(1, r.height);
  if (lastDist) orbit.dist *= labView(currentView).dist / lastDist;
  camera.updateProjectionMatrix();
  needsRender = true;
}
new ResizeObserver(resize).observe(canvas.parentElement);

// 拖动、缩放、平移
const pointers = new Map();
let pinch = null;
canvas.addEventListener("contextmenu", (e) => e.preventDefault());
canvas.addEventListener("pointerdown", (e) => {
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey });
  tween = null;
  stopSpin();
  if (pointers.size === 2) {
    const [a, b] = [...pointers.values()];
    pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2 };
  }
});
canvas.addEventListener("pointermove", (e) => {
  const p = pointers.get(e.pointerId);
  if (!p) return;
  const dx = e.clientX - p.x, dy = e.clientY - p.y;
  p.x = e.clientX;
  p.y = e.clientY;
  if (pointers.size === 2 && pinch) {
    const [a, b] = [...pointers.values()];
    const d = Math.hypot(a.x - b.x, a.y - b.y), mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    orbit.dist = clampDist(orbit.dist * (pinch.d / d));
    pan(mx - pinch.mx, my - pinch.my);
    pinch = { d, mx, my };
  } else if (p.pan) pan(dx, dy);
  else {
    orbit.theta -= dx * 0.006;
    orbit.phi = Math.min(Math.PI - 0.12, Math.max(0.12, orbit.phi - dy * 0.006));
  }
  needsRender = true;
});
const release = (e) => {
  pointers.delete(e.pointerId);
  if (pointers.size < 2) pinch = null;
};
canvas.addEventListener("pointerup", release);
canvas.addEventListener("pointercancel", release);
canvas.addEventListener("wheel", (e) => {
  e.preventDefault();
  tween = null;
  orbit.dist = clampDist(orbit.dist * Math.exp(e.deltaY * 0.0012));
  needsRender = true;
}, { passive: false });
const clampDist = (d) => Math.min(labActive ? 16000 : 3200, Math.max(35, d));
function pan(dx, dy) {
  const h = canvas.clientHeight || 1;
  const k = (2 * orbit.dist * Math.tan((camera.fov * Math.PI) / 360)) / h;
  const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0);
  const up = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 1);
  orbit.target.addScaledVector(right, -dx * k).addScaledVector(up, dy * k);
}

/* ---------------------------------------------------------------- 状态 */

/* ---------------------------------------------------------------- 自制零件：存取与提示词 */

let customVersion = 0;
const MODEL_SLOTS = ["handle", "seat", "hood", "guides"];
const PART_NAMES = { text: "竿标图案", handle: "手把", seat: "轮座", hood: "轮帽", guides: "导环" };

// 零件文件存在浏览器的 IndexedDB 里（模型可能有好几 MB，localStorage 放不下）
let dbPromise = null;
function idb() {
  dbPromise ||= new Promise((resolve, reject) => {
    const req = indexedDB.open("openrod-dressup", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("parts", { keyPath: "id" });
    req.onsuccess = () => {
      const db = req.result;
      db.onversionchange = () => {
        db.close();
        dbPromise = null;
      };
      resolve(db);
    };
    req.onerror = () => {
      dbPromise = null;
      reject(req.error);
    };
  });
  return dbPromise;
}
async function idbDo(mode, fn) {
  const db = await idb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction("parts", mode);
    const req = fn(tx.objectStore("parts"));
    tx.oncomplete = () => resolve(req?.result);
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error || Error("存储被中断"));
  });
}
const partsAll = () => idbDo("readonly", (st) => st.getAll());
const partPut = (rec) => idbDo("readwrite", (st) => st.put(rec));
const partDel = (id) => idbDo("readwrite", (st) => st.delete(id));

const LIMITS = { bytes: 30e6, triangles: 300000, nodes: 3000, texture: 4096, imagePixels: 16e6 };

// 损坏或旧版本的零件记录先清洗再用
function sanitizePartRecord(rec) {
  if (!rec || typeof rec !== "object") return null;
  const slot = rec.slot;
  if (!PART_NAMES[slot] || typeof rec.id !== "string" || !/^u[a-z0-9]{4,20}$/.test(rec.id)) return null;
  const kind = slot === "text" ? "image" : "model";
  if (rec.kind !== kind || !(rec.bytes instanceof ArrayBuffer) || rec.bytes.byteLength > LIMITS.bytes) return null;
  const num = (v, lo, hi, d) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : d);
  const f = rec.fit || {};
  return {
    id: rec.id, slot, kind, bytes: rec.bytes,
    mime: typeof rec.mime === "string" ? rec.mime.slice(0, 40) : "",
    name: (typeof rec.name === "string" && rec.name.trim().slice(0, 16)) || "我的" + PART_NAMES[slot],
    time: Number.isFinite(rec.time) ? rec.time : 0,
    fit: { size: num(f.size, 0.5, 1.6, 1), dx: num(f.dx, -40, 40, 0), dy: num(f.dy, -15, 15, 0), rot: num(Math.round(f.rot / 15) * 15, 0, 345, 0), flip: f.flip === true },
  };
}

function imageKind(bytes) {
  const b = new Uint8Array(bytes, 0, Math.min(12, bytes.byteLength));
  if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return "image/png";
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return "image/jpeg";
  if (String.fromCharCode(...b.slice(0, 4)) === "RIFF" && String.fromCharCode(...b.slice(8, 12)) === "WEBP") return "image/webp";
  return "";
}

// 检查是不是一个自包含的 glTF 2.0 二进制文件，不允许引用外部文件
function checkGlb(bytes) {
  if (bytes.byteLength < 20) throw Error("文件太小，不是 .glb 模型");
  const dv = new DataView(bytes);
  if (dv.getUint32(0, true) !== 0x46546c67) throw Error("不是 .glb 格式（文件头不对）");
  if (dv.getUint32(4, true) !== 2) throw Error("只支持 glTF 2.0");
  if (dv.getUint32(8, true) !== bytes.byteLength) throw Error("文件长度不对，可能没下载完整");
  const jsonLen = dv.getUint32(12, true);
  if (dv.getUint32(16, true) !== 0x4e4f534a || 20 + jsonLen > bytes.byteLength) throw Error("模型数据块损坏");
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 20, jsonLen)));
  const external = [...(json.buffers || []), ...(json.images || [])].some((x) => typeof x.uri === "string" && !x.uri.startsWith("data:"));
  if (external) throw Error("模型引用了外部文件，请让 agent 把贴图和数据都打包进同一个 .glb");
  if ((json.nodes || []).length > LIMITS.nodes) throw Error("模型的节点太多");
}

function checkModel(template) {
  let triangles = 0, meshes = 0;
  template.traverse((o) => {
    if (!o.isMesh) return;
    meshes++;
    const g = o.geometry;
    triangles += (g.index ? g.index.count : g.attributes.position.count) / 3;
    for (const m of [o.material].flat()) {
      for (const t of textures(m)) {
        const img = t.image;
        if (img && Math.max(img.width || 0, img.height || 0) > LIMITS.texture) throw Error(`贴图太大，请控制在 ${LIMITS.texture} 像素以内`);
      }
    }
  });
  if (!meshes) throw Error("模型里没有可显示的形状");
  if (triangles > LIMITS.triangles) throw Error(`模型太复杂（约 ${Math.round(triangles / 1000)} 千个三角面），请控制在 ${LIMITS.triangles / 10000} 万以内`);
  const box = new THREE.Box3().setFromObject(template);
  const size = box.getSize(new THREE.Vector3());
  if (![size.x, size.y, size.z].every((v) => Number.isFinite(v)) || Math.min(size.x, size.y) <= 1e-6) throw Error("模型尺寸不对（是空的或者是扁平的）");
}

function textures(m) {
  return Object.values(m).filter((v) => v && v.isTexture);
}

async function parsePart(rec) {
  if (rec.kind === "image") {
    const mime = imageKind(rec.bytes);
    if (!mime) throw Error("只支持 PNG、JPG 或 WebP 图片");
    const url = URL.createObjectURL(new Blob([rec.bytes], { type: mime }));
    const img = new Image();
    try {
      img.src = url;
      await img.decode();
    } finally {
      URL.revokeObjectURL(url);
    }
    if (img.naturalWidth * img.naturalHeight > LIMITS.imagePixels) throw Error("图片像素太多，请控制在 1600 万像素以内");
    // 画进画布保存，之后不再依赖已撤销的地址
    const c = document.createElement("canvas");
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    c.getContext("2d").drawImage(img, 0, 0);
    return { rec, image: c };
  }
  // 复制一份，确保是本页面自己的 ArrayBuffer（读取器用 instanceof 判断二进制格式）
  const buf = new Uint8Array(rec.bytes).slice().buffer;
  checkGlb(buf);
  const loader = await gltfLoader();
  const gltf = await new Promise((resolve, reject) => loader.parse(buf, "", resolve, reject));
  const template = gltf.scene;
  try {
    checkModel(template);
  } catch (e) {
    disposeTemplate(template);
    throw e;
  }
  return { rec, template };
}

// 释放一个自制模型持有的几何体、材质和贴图（多个网格共用的只释放一次）
function disposeTemplate(template) {
  const geos = new Set(), mats = new Set(), texs = new Set();
  template.traverse((o) => {
    if (!o.isMesh) return;
    geos.add(o.geometry);
    for (const m of [o.material].flat()) {
      mats.add(m);
      textures(m).forEach((t) => texs.add(t));
    }
  });
  geos.forEach((g) => g.dispose());
  texs.forEach((t) => t.dispose());
  mats.forEach((m) => m.dispose());
}

function registerPart(c) {
  const { rec } = c;
  CUSTOM.set(rec.id, c);
  const items = CATALOG[rec.slot].items;
  const item = { id: rec.id, name: rec.name, desc: rec.kind === "image" ? "自己上传的竿标" : "自己上传的模型", custom: true, tags: ["自制"], variants: [{ n: "原样", c: "#9aa3a6" }] };
  const at = items.findIndex((i) => i.id === rec.id);
  if (at >= 0) items[at] = item;
  else items.push(item);
}

async function loadCustomParts() {
  let recs = [];
  try {
    recs = await partsAll();
  } catch {
    return;
  }
  const seen = new Set();
  for (const raw of recs.map(sanitizePartRecord).filter(Boolean).sort((a, b) => a.time - b.time)) {
    if (seen.has(raw.id)) continue;
    seen.add(raw.id);
    try {
      registerPart(await parsePart(raw));
    } catch (e) {
      console.warn("自制零件读取失败", raw.name, e);
    }
  }
}

function promptFor(slot) {
  if (slot === "text") {
    return `请根据我的要求（和附上的参考图）设计一张鱼竿竿身上的竿标图案，用来在 OpenRod 外观搭配室里试装。要求：
1. 格式：PNG，透明背景，只有图案本身。
2. 形状：横向长条，宽高比在 6:1 到 12:1 之间，例如 2400×300 像素。
3. 方向：从左往右读，左边是靠近竿底的一端。
4. 颜色：竿身是深色（如果我说是浅色竿身，就改用深色图案），图案要在竿身上看得清。
5. 图案四周不要留太多空白，也不要加阴影或底色块。
我想要的竿标内容：【在这里写竿名、风格、颜色等想法】`;
  }
  const common = `请根据我附上的这个鱼竿${PART_NAMES[slot]}从各个角度拍的照片，做一个 3D 模型，用来在 OpenRod 外观搭配室里试装。通用要求：
1. 文件格式：一个 .glb 文件（glTF 二进制），材质和贴图都打包在这一个文件里，不要另外的 .bin 或图片文件。
2. 坐标：鱼竿的中心轴就是 X 轴（y=0，z=0）。+X 指向竿梢，-X 指向竿底；+Y 朝上，也就是渔轮和导环所在的那一面。
3. 单位：1 个单位 = 1 毫米，按实物的真实比例做。
4. 只做这一个零件，不要竿身、渔轮、地面、背景、灯光或相机。
5. 三角面不超过 20 万个，文件不超过 20 MB。
6. 材质用 PBR（基础色、金属度、粗糙度），颜色、光泽和照片一致。
7. 如果你不能直接生成模型，就写一段 Blender 或 Python（trimesh）脚本来建模并导出 .glb，运行后把文件给我。
`;
  const detail = {
    handle: `这个零件的具体要求：
- 范围：整套手把，从竿尾的尾塞一直到轮座的后端为止，包括尾握、前握、中间露出的一段竿身和饰环。
- 参考尺寸：总长约 250 mm；握把最粗处直径约 26–30 mm；中间露出的竿身直径约 12 mm。
- 摆放：竿底那一端放在 x=0，整体往 +X 方向延伸。`,
    seat: `这个零件的具体要求：
- 范围：轮座本体，枪柄款要带扳机指托，扳机朝下（-Y 方向）。
- 参考尺寸：长约 105 mm；主体直径约 24–26 mm；中间留直径约 12 mm 的竿身通孔。
- 摆放：靠竿底的那一端放在 x=0，往 +X 延伸；顶部（+Y）是放渔轮脚的槽。`,
    hood: `这个零件的具体要求：
- 范围：轮座前端的锁帽（轮帽），包括最前面收口的小环。
- 参考尺寸：长约 35–45 mm；最粗处直径约 23 mm；前端收到约 13 mm；中间留直径约 11 mm 的通孔。
- 摆放：靠竿底（和轮座相接）的那一端放在 x=0，往 +X 延伸。`,
    guides: `这个零件的具体要求：
- 范围：一个导环，包括陶瓷环、外框、支架和脚。按竿上第一个、也是最大的那个导环来做。
- 参考尺寸：从竿身表面到环顶高约 20 mm；环外径约 16 mm；环所在的平面和竿身垂直（也就是 YZ 平面）。
- 摆放：环的中心放在 x=0；支架的脚贴在 y=0 这个平面上（代表竿身表面），环往 +Y 立起来；脚朝 -X（竿底）方向伸出。网页会自动按比例缩小，套到竿上每一个导环的位置。`,
  }[slot];
  return common + detail;
}

const STORE = "openrod.dressup.v1";
await loadCustomParts();
let sharedLook = false;
let state = loadCurrent();
let rod = null;
let preview = null; // 鼠标悬停试穿时的临时搭配
let past = [], future = [];
let currentTab = "outfits";
let currentView = "handle";
let flash = null;

function loadCurrent() {
  const hash = location.hash.slice(1);
  if (hash.startsWith("look=")) {
    // 用过一次就从地址栏去掉，免得以后刷新又盖掉最新的搭配
    history.replaceState(null, "", location.pathname + location.search);
    try {
      const shared = JSON.parse(decodeURIComponent(escape(atob(hash.slice(5)))));
      if (SLOTS.every(slot => typeof shared?.[slot]?.item === "string") && typeof shared.words?.name === "string") {
        sharedLook = true;
        return sanitize(shared);
      }
    } catch {}
  }
  try {
    return sanitize(JSON.parse(localStorage.getItem(STORE + ".current")));
  } catch {
    return structuredClone(DEFAULT);
  }
}

function showRod(s) {
  if (rod) {
    scene.remove(rod);
    dispose(rod);
  }
  rod = buildRod(s);
  scene.add(rod);
  needsRender = true;
}

function pushPast(snap) {
  past.push(snap);
  if (past.length > 80) past.shift();
}

// 一轮连续打字只记一次「打字前」的样子；换装、撤销、重做之前先把这轮收尾
let wordBefore = null, wordTimer = 0;
function flushWords() {
  clearTimeout(wordTimer);
  if (wordBefore === null) return;
  if (wordBefore !== JSON.stringify(state)) {
    pushPast(wordBefore);
    future = [];
  }
  wordBefore = null;
  try {
    localStorage.setItem(STORE + ".current", JSON.stringify(state));
  } catch {}
  $("undo").disabled = !past.length;
  $("redo").disabled = !future.length;
}

function commit(next, changed) {
  flushWords();
  pushPast(JSON.stringify(state));
  future = [];
  state = sanitize(next);
  afterChange(changed);
}

function afterChange(changed, persist = true) {
  preview = null;
  showRod(state);
  if (changed) flash = { slots: [changed].flat(), t0: performance.now() };
  if (persist) {
    try {
      localStorage.setItem(STORE + ".current", JSON.stringify(state));
    } catch {}
  }
  renderIdentity();
  renderCloset();
  $("undo").disabled = !past.length;
  $("redo").disabled = !future.length;
}

function wear(slot, item, v = 0) {
  const next = structuredClone(state);
  next[slot] = { item, v };
  commit(next, slot);
}

// 轮帽和导环各款共用同一套颜色，换款式时保留当前颜色
function carryVariant(slot, id) {
  if (state[slot].item === id) return state[slot].v;
  const item = CATALOG[slot].items.find((i) => i.id === id);
  return slot === "hood" || slot === "guides" ? Math.min(state[slot].v, item.variants.length - 1) : 0;
}

function tryOn(s) {
  preview = s;
  showRod(s || state);
}

/* ---------------------------------------------------------------- 界面 */

const ICONS = {
  outfits: '<path d="M8 4 4 7l2 4 2-1v10h8V10l2 1 2-4-4-3c-.5 1.5-2 2.5-4 2.5S8.5 5.5 8 4z"/>',
  text: '<path d="M5 6h14M12 6v13M8 19h8"/>',
  handle: '<rect x="3" y="9.5" width="7" height="5" rx="2.4"/><rect x="13" y="9.5" width="8" height="5" rx="2.4"/><path d="M10 12h3"/>',
  seat: '<path d="M3 11h18v3H3zM8 14l-2 5M7 8h10v3H7z"/>',
  hood: '<path d="M5 8h9l4 2v4l-4 2H5z"/><path d="M8 8v8M11 8v8"/>',
  guides: '<circle cx="12" cy="9" r="4.5"/><path d="M9 13 6 19h12l-3-6M3 19h18"/>',
  wraps: '<path d="M3 12h18M7 8v8M10 8v8M13 8v8M16 8v8"/>',
  blank: '<path d="M4 20 20 4M7 21l-3-3M21 7l-3-3"/><circle cx="17" cy="17" r="3"/>',
};
const TABS = [["outfits", "套装"], ...SLOTS.map((s) => [s, CATALOG[s].label])];

function svg(name) {
  return `<svg viewBox="0 0 24 24">${ICONS[name]}</svg>`;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function renderTabs() {
  $("tabs").innerHTML = TABS.map(([id, label]) => `<button data-tab="${id}" aria-pressed="${id === currentTab}">${svg(id)}${label}</button>`).join("");
}

function renderViews() {
  $("views").innerHTML = Object.entries(labActive ? LAB_VIEWS : VIEWS).map(([id, v]) => `<button data-view="${id}" aria-pressed="${id === currentView}">${labActive ? v[0] : v.label}</button>`).join("");
}

function styleTags(s) {
  const count = {};
  for (const slot of SLOTS) {
    const { item, variant } = itemOf(s, slot);
    for (const t of [...(item.tags || []), ...(variant.tags || [])]) if (t !== "自制") count[t] = (count[t] || 0) + 1;
  }
  return Object.entries(count).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([t]) => t);
}

function renderIdentity() {
  $("title").textContent = state.words.name.trim() || "OPENROD";
  $("look").innerHTML = SLOTS.map((slot) => {
    const { item, variant } = itemOf(state, slot);
    return `<span>${CATALOG[slot].label} <b>${esc(item.name)}${item.variants.length > 1 ? "·" + esc(variant.n) : ""}</b></span>`;
  }).join("<span>/</span>");
  $("style").innerHTML = styleTags(state).map((t) => `<span>${esc(t)}风</span>`).join("");
}

function swatchColor(v) {
  if (v.iri) return "conic-gradient(#9fe3ff,#d6a0ff,#ffd59a,#a0ffcf,#9fe3ff)";
  if (v.tone) return v.tone;
  if (v.c2 && v.c2 !== v.c) return `linear-gradient(135deg,${v.c} 50%,${v.c2} 50%)`;
  if (v.tint) return v.tint;
  if (v.wood) return `linear-gradient(135deg,${v.c} 45%,${v.wood} 45%)`;
  return v.c;
}

function renderCloset() {
  const el = $("closet");
  const keepScroll = el.scrollTop;
  let html = "";
  if (currentTab === "outfits") {
    html += `<div class="block"><h3>一键套装 <small>点一下整套换上</small></h3><div class="grid wide">${OUTFITS.map((o, i) => {
      const on = SLOTS.every((s) => o.set[s][0] === state[s].item && o.set[s][1] === state[s].v);
      return `<button class="card" data-outfit="${i}" aria-pressed="${on}"><span class="ph" data-thumb="outfit:${i}"></span><b>${esc(o.name)}</b><small>${esc(o.desc)}</small></button>`;
    }).join("")}</div><p class="note">套装只换外观，不会改你写的竿名、参数和签名。换上以后还可以到各个分类里单独再换某一件。</p></div>`;
    html += `<div class="block"><h3>现在穿的</h3>${SLOTS.map((slot) => {
      const { item, variant } = itemOf(state, slot);
      return `<button class="card outfit" data-tab="${slot}" style="margin-bottom:6px;width:100%"><span class="ph" data-thumb="${slot}:${item.id}:cur" style="width:118px"></span><div><b>${CATALOG[slot].label}：${esc(item.name)}</b><small>${esc(variant.n)} · 点这里去换</small></div></button>`;
    }).join("")}</div>`;
  } else {
    const cat = CATALOG[currentTab];
    const { item: worn, variant } = itemOf(state, currentTab);
    html += `<div class="block"><h3>${cat.label} <small>停在卡片上试穿，点一下穿上</small></h3><div class="grid ${cat.wide ? "wide" : ""}">${cat.items.map((it) => {
      const on = it.id === worn.id;
      const tag = on ? "穿戴中" : it.custom ? "自制" : "";
      return `<button class="card" data-wear="${it.id}" aria-pressed="${on}">${tag ? `<span class="tag">${tag}</span>` : ""}<span class="ph" data-thumb="${currentTab}:${it.id}"></span><b>${esc(it.name)}</b><small>${esc(it.desc)}</small></button>`;
    }).join("")}${PART_NAMES[currentTab] ? `<button class="card upload" data-upload="${currentTab}"><span class="ph"><i>＋</i></span><b>上传新${PART_NAMES[currentTab]}</b><small>${currentTab === "text" ? "用 agent 画的图" : "用 agent 做的模型"}</small></button>` : ""}</div></div>`;
    if (worn.custom) html += fitPanel(worn);
    if (worn.variants.length > 1) {
      html += `<div class="block"><h3>${esc(worn.name)} · 换个颜色 <small>${esc(variant.n)}</small></h3><div class="swatches">${worn.variants.map((v, i) => `<button data-variant="${i}" aria-pressed="${i === state[currentTab].v}"><i style="--c:${swatchColor(v)}"></i>${esc(v.n)}</button>`).join("")}</div></div>`;
    }
    if (currentTab === "text") {
      const w = state.words;
      html += `<div class="block"><h3>写上你的字</h3>
        <label class="field">竿名<input data-word="name" maxlength="18" value="${esc(w.name)}"></label>
        <label class="field">型号参数<input data-word="spec" maxlength="40" value="${esc(w.spec)}"></label>
        <label class="field">签名<input data-word="sign" maxlength="16" value="${esc(w.sign)}"></label>
        <p class="note">文字印在轮帽前面那一段竿身上。印章款会用签名的第一个字做印。</p></div>`;
    }
    if (currentTab === "wraps") html += `<p class="note">绑线会同时用在每个导环的脚上，以及轮帽前面的一圈装饰绑线。</p>`;
  }
  el.innerHTML = html;
  el.scrollTop = keepScroll;
  queueThumbs();
}

function fitPanel(item) {
  const f = CUSTOM.get(item.id).rec.fit;
  const model = currentTab !== "text";
  const row = (key, label, min, max, step, value, unit) => `<label class="fit"><span>${label}</span><input type="range" data-fit="${key}" min="${min}" max="${max}" step="${step}" value="${value}"><output>${value}${unit}</output></label>`;
  return `<div class="block"><h3>调整「${esc(item.name)}」 <small>方向不对、大小不合适时用</small></h3>
    ${row("size", "大小", 50, 160, 1, Math.round(f.size * 100), "%")}
    ${row("dx", "前后挪动", -40, 40, 0.5, f.dx, " mm")}
    ${row("dy", "上下挪动", -15, 15, 0.25, f.dy, " mm")}
    ${model ? row("rot", "绕竿身转", 0, 345, 15, f.rot, "°") : ""}
    ${model ? `<label class="fit"><span>前后掉头</span><input type="checkbox" data-fit="flip" ${f.flip ? "checked" : ""}><output></output></label>` : ""}
    <div class="row2" style="margin-top:14px"><button class="secondary" data-refit="1">恢复自动摆放</button><button class="secondary" data-delete="1">删除这个零件</button></div>
    <p class="note">${model ? "网页会自动把模型缩放到这个位置该有的长度，并对准竿身中心。如果模型朝向反了，试试「前后掉头」或「绕竿身转」。" : "图片会贴在轮帽前面那段竿身上，后面接着印型号参数。"}</p></div>`;
}

// 每个零件各自一个延迟保存；删除零件前会取消它
const fitTimers = new Map();
const deleting = new Set();
function saveFit(id) {
  clearTimeout(fitTimers.get(id));
  fitTimers.delete(id);
  const c = CUSTOM.get(id);
  if (c && !deleting.has(id)) partPut(c.rec).catch(() => toast("调整没能存下来，刷新后会恢复原样"));
}
function setFit(key, value) {
  const id = state[currentTab].item;
  const c = CUSTOM.get(id);
  if (!c) return;
  c.rec.fit[key] = value;
  customVersion++;
  showRod(state);
  clearTimeout(fitTimers.get(id));
  fitTimers.set(id, setTimeout(() => saveFit(id), 400));
}

let uploadSlot = "", uploadToken = 0;
function openUpload(slot) {
  uploadSlot = slot;
  uploadToken++;
  const isImage = slot === "text";
  openModal(`上传新${PART_NAMES[slot]}`, `
    <h3>第 1 步：把提示词发给你的 agent</h3>
    <p class="note" style="margin:0 0 10px">复制下面这段话，${isImage ? "加上你的想法和参考图" : "连同这个零件<b>各个角度</b>的照片"}，一起发给你常用的 AI 助手（比如 Claude、ChatGPT 或 Codex），让它生成一个${isImage ? "透明背景的 PNG 图片" : " .glb 模型文件"}。</p>
    <textarea id="prompt" readonly rows="9">${esc(promptFor(slot))}</textarea>
    <div class="row2" style="margin:8px 0 18px"><button class="secondary" data-copy="1">复制提示词</button></div>
    <h3>第 2 步：把它给你的文件传上来</h3>
    <label class="field">起个名字<input id="pname" maxlength="16" value="我的${PART_NAMES[slot]}"></label>
    <label class="field">选择文件（${isImage ? "PNG、WebP 或 JPG" : ".glb"}，30 MB 以内）<input id="pfile" type="file" accept="${isImage ? "image/png,image/webp,image/jpeg" : ".glb,model/gltf-binary"}"></label>
    <div class="row2" style="margin-top:14px"><button class="primary" data-upload-go="1">上传并试穿</button></div>
    <p class="note" id="perr"></p>`);
}

async function uploadGo(button) {
  // 开始时就记下槽位、名字、文件和这次弹窗的编号，中途换了弹窗也不会串
  const slot = uploadSlot, token = uploadToken;
  const file = $("pfile").files[0];
  const name = $("pname").value.trim().slice(0, 16) || "我的" + PART_NAMES[slot];
  const current = () => token === uploadToken && modal.open;
  const err = (m) => current() && ($("perr").textContent = m);
  if (!file) return err("先选一个文件。");
  if (file.size > LIMITS.bytes) return err("文件太大了，请控制在 30 MB 以内。");
  const isImage = slot === "text";
  if (!isImage && !/\.glb$/i.test(file.name)) return err("请选 .glb 文件。如果 agent 给的是 .gltf 加 .bin，请让它重新导出成一个 .glb。");
  button.disabled = true;
  err("正在读取…");
  let part;
  try {
    // 复制成本页面自己的 ArrayBuffer（文件可能来自别的窗口）
    const bytes = new Uint8Array(await file.arrayBuffer()).slice().buffer;
    const rec = sanitizePartRecord({ id: "u" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), slot, name, kind: isImage ? "image" : "model", mime: file.type, bytes, fit: { ...FIT_DEFAULT }, time: Date.now() });
    if (!rec) throw Error("文件内容不对");
    part = await parsePart(rec);
  } catch (e) {
    button.disabled = false;
    return err(`读不了这个文件：${e?.message || e}。请让 agent 按提示词重新导出。`);
  }
  let saved = true;
  try {
    await partPut(part.rec);
  } catch {
    saved = false;
  }
  registerPart(part);
  if (current()) modal.close();
  if (currentTab !== slot) selectTab(slot);
  wear(slot, part.rec.id, 0);
  toast(saved ? `「${part.rec.name}」已经穿上了` : `已穿上，但这个浏览器存不下文件，刷新后会消失`);
}

async function deletePart(id) {
  const c = CUSTOM.get(id);
  if (!c || deleting.has(id)) return;
  deleting.add(id);
  clearTimeout(fitTimers.get(id));
  fitTimers.delete(id);
  try {
    await partDel(id);
  } catch {
    deleting.delete(id);
    toast("删除没成功，请再试一次");
    renderCloset();
    return;
  }
  CUSTOM.delete(id);
  const slot = c.rec.slot, items = CATALOG[slot].items;
  const at = items.findIndex((i) => i.id === id);
  if (at >= 0) items.splice(at, 1);
  customVersion++;
  if (state[slot].item === id) {
    const next = structuredClone(state);
    next[slot] = { item: items[0].id, v: 0 };
    commit(next, slot);
  } else {
    if (preview) tryOn(null);
    renderCloset();
  }
  if (c.template) disposeTemplate(c.template);
  deleting.delete(id);
  toast(`已删除「${c.rec.name}」`);
}

/* ---------------------------------------------------------------- 衣橱缩略图 */

const THUMB = {
  text: { target: [490, 0, 0], dist: 105, theta: -0.12, phi: 1.32, w: 320, h: 180 },
  handle: { target: [170, -2, 0], dist: 470, theta: -0.35, phi: 1.2, w: 320, h: 180 },
  seat: { target: [305, -9, 0], dist: 160, theta: -0.45, phi: 1.22, w: 240, h: 180 },
  hood: { target: [380, 0, 0], dist: 88, theta: -0.45, phi: 1.12, w: 240, h: 180 },
  guides: { target: [741, 8, 0], dist: 52, theta: -0.75, phi: 1.12, w: 240, h: 180 },
  wraps: { target: [740, 6, 0], dist: 40, theta: -0.65, phi: 1.2, w: 240, h: 180 },
  blank: { target: [600, 0, 0], dist: 560, theta: -0.35, phi: 1.2, w: 320, h: 180 },
  outfit: { target: [240, -4, 0], dist: 470, theta: -0.42, phi: 1.15, w: 320, h: 180 },
};
const thumbCam = new THREE.PerspectiveCamera(30, 4 / 3, 1, 20000);
const thumbCache = new Map();
let thumbTimer = 0;

function queueThumbs() {
  clearTimeout(thumbTimer);
  thumbTimer = setTimeout(drawThumbs, 60);
}

function thumbState(key) {
  const [slot, id, cur] = key.split(":");
  if (slot === "outfit") return { ...structuredClone(state), ...fromOutfit(OUTFITS[+id]) };
  const s = structuredClone(state);
  if (!cur) s[slot] = { item: id, v: carryVariant(slot, id) };
  return s;
}

// 在主画布左下角临时画一张小图再拷出来，画完立刻恢复主视图
function shoot(view, w, h, s) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const src = renderer.domElement;
  const k = Math.min(1, src.width / w, src.height / h);
  const pw = Math.floor(w * k), ph = Math.floor(h * k);
  if (pw < 1 || ph < 1) return c; // 画布还没显示出来
  const temp = s ? buildRod(s) : null;
  const viewport = renderer.getViewport(new THREE.Vector4());
  const clear = renderer.getClearColor(new THREE.Color()), alpha = renderer.getClearAlpha();
  try {
    if (temp) {
      scene.remove(rod);
      scene.add(temp);
    }
    const pr = renderer.getPixelRatio();
    thumbCam.aspect = w / h;
    thumbCam.updateProjectionMatrix();
    applyOrbit(thumbCam, { target: new THREE.Vector3(...view.target), dist: view.dist, theta: view.theta, phi: view.phi });
    renderer.setScissorTest(true);
    renderer.setViewport(0, 0, pw / pr, ph / pr);
    renderer.setScissor(0, 0, pw / pr, ph / pr);
    renderer.setClearColor(0x000000, 0);
    renderer.clear();
    renderer.render(scene, thumbCam);
    c.getContext("2d").drawImage(src, 0, src.height - ph, pw, ph, 0, 0, w, h);
  } finally {
    renderer.setScissorTest(false);
    renderer.setViewport(viewport);
    renderer.setClearColor(clear, alpha);
    if (temp) {
      scene.remove(temp);
      dispose(temp);
      scene.add(rod);
    }
    needsRender = true;
  }
  return c;
}

function renderThumb(key) {
  const slot = key.split(":")[0];
  const s = thumbState(key);
  const sig = key + JSON.stringify(s) + customVersion;
  if (thumbCache.has(sig)) return thumbCache.get(sig);
  const spec = THUMB[slot];
  const url = shoot(spec, spec.w, spec.h, s).toDataURL("image/png");
  if (thumbCache.size > 300) thumbCache.clear();
  thumbCache.set(sig, url);
  return url;
}

function drawThumbs() {
  if (labActive) return;
  const slots = [...document.querySelectorAll("[data-thumb]")];
  if (!slots.length) return;
  // 嵌在工作台的隐藏标签页里时画布尺寸为 0，等显示出来再画
  if (canvas.clientWidth < 50 || canvas.clientHeight < 50) {
    thumbTimer = setTimeout(drawThumbs, 400);
    return;
  }
  for (const el of slots) {
    const img = document.createElement("img");
    img.alt = "";
    img.src = renderThumb(el.dataset.thumb);
    if (el.style.width) img.style.width = el.style.width;
    el.replaceWith(img);
  }
  needsRender = true;
  render();
}

/* ---------------------------------------------------------------- 标注点 */

const MARKERS = [
  { slot: "handle", label: "手把", at: [205, 13.5, 0], view: "handle" },
  { slot: "seat", label: "轮座", at: [300, 13, 0], view: "seat" },
  { slot: "hood", label: "轮帽", at: [370, 12, 0], view: "hood" },
  { slot: "text", label: "竿身文字", at: [520, 6, 0], view: "text" },
  { slot: "guides", label: "导环", at: [746, 21, 0], view: "guides" },
];

function renderMarkers() {
  $("markers").innerHTML = MARKERS.map((m) => `<button class="marker" data-marker="${m.slot}" aria-pressed="${m.slot === currentTab}">${m.label}</button>`).join("");
}

function placeMarkers() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const v = new THREE.Vector3();
  const shown = [];
  for (const el of $("markers").children) {
    const m = MARKERS.find((x) => x.slot === el.dataset.marker);
    v.set(...m.at).project(camera);
    const x = ((v.x + 1) / 2) * w, y = ((1 - v.y) / 2) * h;
    const visible = v.z < 1 && x > 40 && x < w - 40 && y > 140 && y < h - 70 && !shown.some(([a, b]) => Math.hypot(a - x, b - y) < 70);
    el.hidden = !visible;
    if (visible) {
      shown.push([x, y]);
      el.style.left = x + "px";
      el.style.top = y + "px";
    }
  }
}

/* ---------------------------------------------------------------- 主循环 */

function render() {
  applyOrbit(camera, orbit);
  renderer.render(scene, camera);
  if (!labActive) placeMarkers();
}

function loop() {
  requestAnimationFrame(loop);
  // 用 performance.now()：被节流的 iframe 里 rAF 给的时间戳可能比动画起点还早
  const now = performance.now();
  if (tween) {
    const k = Math.min(1, Math.max(0, (now - tween.t0) / 650)), e = 1 - Math.pow(1 - k, 3);
    const f = tween.from, t = tween.to;
    orbit.target.fromArray(f.target.map((a, i) => a + (t.target[i] - a) * e));
    orbit.dist = f.dist * Math.pow(t.dist / f.dist, e);
    orbit.theta = f.theta + (t.theta - f.theta) * e;
    orbit.phi = f.phi + (t.phi - f.phi) * e;
    if (k === 1) tween = null;
    needsRender = true;
  }
  if (spinning) {
    orbit.theta += 0.004;
    needsRender = true;
  }
  if (flash && rod) {
    const k = Math.max(0, (now - flash.t0) / 650);
    const glow = k >= 1 ? 0 : Math.sin(Math.PI * k) * 0.35;
    rod.traverse((o) => {
      if (o.isMesh && !o.userData.shared && flash.slots.includes(o.userData.slot) && o.material.emissive) o.material.emissive.setScalar(glow);
    });
    if (k >= 1) flash = null;
    needsRender = true;
  }
  if (needsRender) {
    needsRender = false;
    render();
  }
}

function stopSpin() {
  spinning = false;
  $("spin").setAttribute("aria-pressed", "false");
}

/* ---------------------------------------------------------------- 事件 */

function selectTab(tab) {
  currentTab = tab;
  renderTabs();
  renderMarkers();
  renderCloset();
  const view = tab === "outfits" ? "handle" : CATALOG[tab].view;
  if (view !== currentView || tab !== "outfits") goView(view);
}

$("tabs").addEventListener("click", (e) => {
  const b = e.target.closest("[data-tab]");
  if (b) selectTab(b.dataset.tab);
});
$("views").addEventListener("click", (e) => {
  const b = e.target.closest("[data-view]");
  if (b) {
    if (labActive) stopSpin();
    goView(b.dataset.view);
  }
});
$("markers").addEventListener("click", (e) => {
  const b = e.target.closest("[data-marker]");
  if (b) selectTab(b.dataset.marker);
});

const closet = $("closet");
closet.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.tab) return selectTab(b.dataset.tab);
  if (b.dataset.outfit) {
    const o = OUTFITS[+b.dataset.outfit];
    commit({ ...structuredClone(state), ...fromOutfit(o) }, SLOTS);
    toast(`换上了「${o.name}」`);
    return;
  }
  if (b.dataset.wear) {
    if (b.dataset.wear === state[currentTab].item) return;
    wear(currentTab, b.dataset.wear, carryVariant(currentTab, b.dataset.wear));
    return;
  }
  if (b.dataset.variant) return wear(currentTab, state[currentTab].item, +b.dataset.variant);
  if (b.dataset.upload) return openUpload(b.dataset.upload);
  if (b.dataset.refit) {
    const id = state[currentTab].item, c = CUSTOM.get(id);
    if (!c) return;
    c.rec.fit = { ...FIT_DEFAULT };
    setFit("size", 1);
    saveFit(id);
    renderCloset();
    return;
  }
  if (b.dataset.delete) {
    if (!b.dataset.armed) {
      b.dataset.armed = "1";
      b.textContent = "再点一次确认删除";
      return;
    }
    deletePart(state[currentTab].item);
  }
});
closet.addEventListener("change", (e) => {
  const k = e.target.dataset.fit;
  if (!k) return;
  if (k === "flip") setFit("flip", e.target.checked);
  saveFit(state[currentTab].item);
  renderCloset();
});

let hoverTimer = 0;
closet.addEventListener("pointerover", (e) => {
  if (e.pointerType !== "mouse") return;
  const b = e.target.closest("[data-wear],[data-outfit],[data-variant]");
  clearTimeout(hoverTimer);
  hoverTimer = setTimeout(() => {
    if (!b) return preview && tryOn(null);
    const s = structuredClone(state);
    if (b.dataset.outfit) Object.assign(s, fromOutfit(OUTFITS[+b.dataset.outfit]));
    else if (b.dataset.wear) s[currentTab] = { item: b.dataset.wear, v: carryVariant(currentTab, b.dataset.wear) };
    else s[currentTab] = { ...state[currentTab], v: +b.dataset.variant };
    tryOn(s);
  }, 90);
});
closet.addEventListener("pointerleave", () => {
  clearTimeout(hoverTimer);
  if (preview) tryOn(null);
});

closet.addEventListener("input", (e) => {
  const fk = e.target.dataset.fit;
  if (fk && fk !== "flip") {
    const v = Number(e.target.value);
    setFit(fk, fk === "size" ? v / 100 : v);
    e.target.nextElementSibling.textContent = v + { size: "%", dx: " mm", dy: " mm", rot: "°" }[fk];
    return;
  }
  const k = e.target.dataset.word;
  if (!k) return;
  clearTimeout(wordTimer);
  if (wordBefore === null) wordBefore = JSON.stringify(state);
  state.words[k] = e.target.value;
  $("title").textContent = state.words.name.trim() || "OPENROD";
  showRod(state);
  wordTimer = setTimeout(flushWords, 600);
});
closet.addEventListener("focusout", (e) => {
  if (e.target.dataset?.word) flushWords();
});

$("undo").addEventListener("click", () => {
  flushWords();
  if (!past.length) return;
  future.push(JSON.stringify(state));
  state = sanitize(JSON.parse(past.pop()));
  afterChange(SLOTS);
});
$("redo").addEventListener("click", () => {
  flushWords();
  if (!future.length) return;
  pushPast(JSON.stringify(state));
  state = sanitize(JSON.parse(future.pop()));
  afterChange(SLOTS);
});
$("restore").addEventListener("click", () => commit({ ...structuredClone(DEFAULT), words: state.words }, SLOTS));
$("reset").addEventListener("click", () => { stopSpin(); goView(currentView); });
$("spin").addEventListener("click", () => {
  spinning = !spinning;
  $("spin").setAttribute("aria-pressed", String(spinning));
});

$("dice").addEventListener("click", () => {
  const next = structuredClone(state);
  for (const slot of SLOTS) {
    const items = CATALOG[slot].items.filter((i) => slot !== "wraps" || i.id !== "clear");
    const it = items[Math.floor(Math.random() * items.length)];
    next[slot] = { item: it.id, v: Math.floor(Math.random() * it.variants.length) };
  }
  commit(next, SLOTS);
  const tags = styleTags(state);
  toast(`随机搭配：${tags.length ? tags.join(" · ") + "风" : "混搭风"}`);
  canvas.classList.remove("pop");
  void canvas.offsetWidth;
  canvas.classList.add("pop");
});

/* ---------------------------------------------------------------- 保存、我的搭配、海报 */

const LOOKS = STORE + ".looks";
function readLooks() {
  try {
    const list = JSON.parse(localStorage.getItem(LOOKS) || "[]");
    if (!Array.isArray(list)) return [];
    return list.filter((l) => l && typeof l === "object" && l.state && typeof l.state === "object").map((l) => ({
      name: typeof l.name === "string" ? l.name.slice(0, 60) : "未命名搭配",
      state: sanitize(l.state),
      thumb: typeof l.thumb === "string" && l.thumb.startsWith("data:image/") ? l.thumb : "",
      time: Number.isFinite(l.time) ? l.time : Date.now(),
    }));
  } catch {
    return [];
  }
}

function snapshot(w = 320, h = 180) {
  render();
  const src = renderer.domElement;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const g = c.getContext("2d");
  if (!src.width || !src.height) return c;
  const k = Math.max(w / src.width, h / src.height);
  g.drawImage(src, (w - src.width * k) / 2, (h - src.height * k) / 2, src.width * k, src.height * k);
  return c;
}

$("save").addEventListener("click", () => {
  const looks = readLooks();
  const name = `${state.words.name.trim() || "OPENROD"} · ${styleTags(state)[0] || "混搭"}风`;
  looks.unshift({ name, state, thumb: snapshot().toDataURL("image/jpeg", 0.82), time: Date.now() });
  try {
    localStorage.setItem(LOOKS, JSON.stringify(looks.slice(0, 30)));
    toast("已保存到「我的搭配」");
  } catch {
    toast("这个浏览器不让保存，可以用「出海报」把图存下来");
  }
});

const modal = $("modal");
function openModal(title, html) {
  $("dtitle").textContent = title;
  $("dbody").innerHTML = html;
  if (!modal.open) modal.showModal();
}
$("dclose").addEventListener("click", () => modal.close());
modal.addEventListener("click", (e) => {
  if (e.target === modal) modal.close();
});

function showLooks() {
  const looks = readLooks();
  openModal("我的搭配", looks.length ? looks.map((l, i) => `<div class="saved"><img src="${esc(l.thumb || "")}" alt=""><div><b>${esc(l.name)}</b><small>${new Date(l.time).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" })}</small></div><button class="secondary" data-open="${i}">穿上</button><button data-del="${i}" title="删除"><svg viewBox="0 0 24 24"><path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/></svg></button></div>`).join("") : '<p class="note">还没有保存过搭配。搭好以后点右上角的「保存」，就会出现在这里。</p>');
}
$("mine").addEventListener("click", showLooks);
$("dbody").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.copy) {
    const text = $("prompt").value;
    $("prompt").select();
    navigator.clipboard?.writeText(text).then(() => toast("提示词已复制"), () => toast("请手动全选复制"));
    return;
  }
  if (b.dataset.uploadGo) return uploadGo(b);
  const looks = readLooks();
  if (b.dataset.open) {
    commit(looks[+b.dataset.open].state, SLOTS);
    modal.close();
    toast("已换上这套搭配");
  } else if (b.dataset.del) {
    looks.splice(+b.dataset.del, 1);
    try {
      localStorage.setItem(LOOKS, JSON.stringify(looks));
    } catch {
      toast("删除没成功");
    }
    showLooks();
  } else if (b.dataset.download) {
    const a = document.createElement("a");
    a.href = $("dbody").querySelector("img.poster").src;
    a.download = `${state.words.name.trim() || "OpenRod"}-搭配海报.png`;
    a.click();
  } else if (b.dataset.link) {
    const url = location.href.split("#")[0] + "#look=" + btoa(unescape(encodeURIComponent(JSON.stringify(state))));
    const missing = SLOTS.some((slot) => CUSTOM.has(state[slot].item));
    navigator.clipboard?.writeText(url).then(() => toast(missing ? "链接已复制。自制零件不在链接里，别的电脑上会换回默认款" : "搭配链接已复制"), () => toast("复制失败了"));
  }
});

$("poster").addEventListener("click", () => {
  const W = 1080, H = 1440;
  const c = document.createElement("canvas");
  c.width = W;
  c.height = H;
  const g = c.getContext("2d");
  const bg = g.createRadialGradient(W * 0.5, H * 0.42, 50, W * 0.5, H * 0.45, H * 0.8);
  bg.addColorStop(0, "#ffffff");
  bg.addColorStop(1, "#dfe5e5");
  g.fillStyle = bg;
  g.fillRect(0, 0, W, H);
  const shot = shoot({ target: [228, -6, 0], dist: 800, theta: -0.4, phi: 1.15 }, W, 780, preview ? state : null);
  g.drawImage(shot, 0, 240, W, 780);
  g.fillStyle = "#0f7a6a";
  g.fillRect(72, 86, 8, 26);
  g.fillStyle = "#1b2326";
  g.font = '700 26px "Helvetica Neue",Arial,"PingFang SC",sans-serif';
  g.fillText("OpenRod 外观搭配", 96, 108);
  g.font = 'italic 900 96px Arial,"PingFang SC",sans-serif';
  g.fillText(state.words.name.trim() || "OPENROD", 66, 210);
  const tags = styleTags(state);
  g.font = '600 26px "Helvetica Neue",Arial,"PingFang SC",sans-serif';
  let tx = 72;
  for (const t of tags) {
    const label = t + "风";
    const w = g.measureText(label).width + 30;
    g.fillStyle = "#ffffff";
    g.strokeStyle = "#d3dada";
    g.beginPath();
    g.roundRect(tx, 1030, w, 44, 22);
    g.fill();
    g.stroke();
    g.fillStyle = "#2f3b3e";
    g.fillText(label, tx + 15, 1061);
    tx += w + 12;
  }
  SLOTS.forEach((slot, i) => {
    const { item, variant } = itemOf(state, slot);
    const col = i % 2, row = Math.floor(i / 2);
    const x = 72 + col * 480, y = 1130 + row * 64;
    g.fillStyle = variant.iri ? "#8f7fe0" : variant.tone || variant.tint || variant.c;
    g.beginPath();
    g.arc(x + 14, y - 9, 13, 0, TAU);
    g.fill();
    g.strokeStyle = "#0002";
    g.stroke();
    g.fillStyle = "#6c7578";
    g.font = '500 24px "Helvetica Neue",Arial,"PingFang SC",sans-serif';
    g.fillText(CATALOG[slot].label, x + 40, y);
    g.fillStyle = "#1b2326";
    g.font = '650 26px "Helvetica Neue",Arial,"PingFang SC",sans-serif';
    g.fillText(`${item.name} · ${variant.n}`, x + 160, y);
  });
  g.fillStyle = "#8a9396";
  g.font = '400 20px "Helvetica Neue",Arial,"PingFang SC",sans-serif';
  g.fillText("外观预览仅供搭配参考，尺寸和配色以实物为准", 72, H - 50);
  openModal("搭配海报", `<img class="poster" src="${c.toDataURL("image/png")}" alt="搭配海报"><div class="row2"><button class="primary" data-download="1">下载海报</button><button class="secondary" data-link="1">复制搭配链接</button></div><p class="note">手机上可以长按图片保存。搭配链接只在装了这个页面的电脑上能打开。</p>`);
});

let toastTimer = 0;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.hidden = true), 2200);
}

/* 低可视度整竿只供预览，独立于衣橱、历史记录和浏览器存档。
   坐标沿用 a7 轮座原点。视角给出横向画幅，竖屏下也能看全字标。 */
const LAB_VIEWS = {
  signature: ["轮座", 95, -4, 290, 171, 99],
  display: ["展示面", 162, 0, 139, 174, 85],
  spec: ["规格面", 162, 0, 139, 5, 85],
  warning: ["底部警示", 319, 0, 121, 180, 179],
  badge: ["铭牌", 64, 8, 60, 180, 12],
  sleeve: ["锁头", 125, 0, 59, 172, 85],
  grip: ["握柄", -1, -5, 549, 173, 96],
  guide: ["首导环", 497, 7, 80, 198, 78],
  full: ["整竿", 751, 0, 2150, 180, 88],
};

const labHelp = $("help").textContent;
function labView(name) {
  const [, x, y, width, az, polar] = LAB_VIEWS[name];
  const span = Math.max(width / Math.max(camera.aspect, .1), width > 400 ? 110 : 56);
  return { target: [x, y, 0], dist: span / (2 * Math.tan(camera.fov * Math.PI / 360)),
    theta: THREE.MathUtils.degToRad(az), phi: THREE.MathUtils.degToRad(polar) };
}

async function loadLabModel() {
  const inline = $("low-vis-src");
  let bytes;
  if (inline) {
    bytes = Uint8Array.from(atob(inline.textContent), ch => ch.charCodeAt(0)).buffer;
  } else {
    const response = await fetch("./low-vis.glb");
    if (!response.ok) throw new Error("GLB " + response.status);
    bytes = await response.arrayBuffer();
  }
  const loader = await gltfLoader();
  // 仅此模型使用 img 解码内嵌 PNG，沿用工作台的 img-src blob: 策略。
  loader.register(parser => {
    parser.textureLoader = new THREE.TextureLoader(parser.options.manager);
    return { name: "OpenRodPreviewImages" };
  });
  const model = (await loader.parseAsync(bytes, "")).scene;
  const maps = new Set();
  model.traverse(obj => {
    const map = obj.material?.map;
    if (map) {
      maps.add(map);
      map.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
    }
  });
  if (maps.size !== 5) {
    dispose(model);
    throw new Error("低可视度涂装贴图缺失");
  }
  return model;
}

async function openLab(initial = false) {
  if (labActive) return;
  clearTimeout(hoverTimer);
  clearTimeout(thumbTimer);
  if (preview) tryOn(null);
  stopSpin();
  tween = null;
  previousView = { name: currentView, target: orbit.target.toArray(), dist: orbit.dist, theta: orbit.theta, phi: orbit.phi };
  labActive = true;
  document.body.classList.add("lab");
  $("exit-lab").textContent = initial ? "开始搭配" : "← 返回搭配";
  if (!initial) $("exit-lab").focus({ preventScroll: true });
  $("help").textContent = "拖动旋转 · 滚轮缩放 · 右键平移 · 67 和 XX 为示意";
  $("loading").textContent = "正在载入低可视度涂装…";
  $("loading").hidden = false;
  rod.visible = false;
  resize();
  goView(initial ? "signature" : "display", false);
  try {
    labRequest ??= loadLabModel();
    labModel = await labRequest;
    if (labActive && !labModel.parent) scene.add(labModel, labFill);
  } catch (error) {
    labRequest = null;
    if (!labActive) return;
    console.error(error);
    closeLab();
    toast("涂装预览加载失败，请重新打开预览");
  } finally {
    $("loading").hidden = true;
    needsRender = true;
  }
}

function closeLab() {
  if (!labActive) return;
  stopSpin();
  tween = null;
  if (labModel) scene.remove(labModel, labFill);
  rod.visible = true;
  labActive = false;
  document.body.classList.remove("lab");
  $("loading").hidden = true;
  $("help").textContent = labHelp;
  currentView = previousView.name;
  setOrbit(previousView);
  renderViews();
  resize();
  queueThumbs();
  $("open-lab").focus({ preventScroll: true });
}
$("open-lab").addEventListener("click", () => openLab());
$("exit-lab").addEventListener("click", closeLab);
window.addEventListener("keydown", e => {
  if (e.key === "Escape" && labActive) closeLab();
});

/* ---------------------------------------------------------------- 启动 */

if (window.top !== window) document.body.classList.add("embedded");
renderTabs();
renderViews();
renderMarkers();
resize();
goView("handle", false);
// 打开分享或预览不会覆盖本机当前搭配，实际换装后再保存。
afterChange(null, false);
$("loading").hidden = true;
$("open-lab").disabled = false;
requestAnimationFrame(loop);
// 旧版会自动保存未编辑的初始套装。只把初始状态视为默认，分享链接总是优先。
const useDisplayRod = !sharedLook && (location.hash === "#low-vis" ||
  document.body.dataset.preview === "low-vis" || JSON.stringify(state) === JSON.stringify(DEFAULT));
if (useDisplayRod) {
  // 工作台启动时外观页可能尚未显示，等到可见再取整竿文件。
  if (canvas.clientWidth) openLab(true);
  else {
    const onVisible = new ResizeObserver(() => {
      if (!canvas.clientWidth) return;
      onVisible.disconnect();
      openLab(true);
    });
    onVisible.observe(canvas);
  }
}
window.__dressup = { state: () => state, goView, selectTab, render, wear, scene, camera, orbit, renderer };
