"use strict";
/* K552 Studio — interfaz. Sin dependencias externas: funciona sin internet. */

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "style") n.style.cssText = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const k of kids) n.append(k);
  return n;
};

async function api(path, body) {
  const r = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "X-Token": TOKEN, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.status);
  return r.json();
}

/* ---------------------------------------------------------------- modos */
// v = valor en el cable (verificado). dir: lr | ud. rnd: admite multicolor. forced: siempre multicolor.
const MODES = [
  { v: 6, name: "Estático", color: 1, rnd: 1, g: "linear-gradient(90deg,var(--accent),var(--accent))" },
  { v: 5, name: "Respiración", color: 1, rnd: 1, speed: 1, g: "linear-gradient(90deg,#0000,var(--accent),#0000)" },
  { v: 2, name: "Ola", color: 1, rnd: 1, speed: 1, dir: "lr", g: "linear-gradient(90deg,#ff2d55,#ffd60a,#30d158,#0a84ff,#bf5af2,#ff2d55)" },
  { v: 1, name: "Ola corta", color: 1, rnd: 1, speed: 1, dir: "lr", g: "repeating-linear-gradient(90deg,#ff2d55,#30d158 20%,#0a84ff 40%,#ff2d55 60%)" },
  { v: 3, name: "Rueda", color: 1, rnd: 1, speed: 1, dir: "lr", g: "conic-gradient(#ff2d55,#ffd60a,#30d158,#0a84ff,#bf5af2,#ff2d55)" },
  { v: 4, name: "Espectro", speed: 1, g: "linear-gradient(90deg,#ff2d55,#30d158,#0a84ff,#ff2d55)" },
  { v: 12, name: "Arcoíris vertical", color: 1, rnd: 1, speed: 1, dir: "ud", g: "linear-gradient(180deg,#ff2d55,#ffd60a,#30d158,#0a84ff)" },
  { v: 18, name: "Círculo arcoíris", forced: 1, g: "radial-gradient(circle,#ff2d55,#ffd60a,#30d158,#0a84ff,#bf5af2)" },
  { v: 7, name: "Reactivo", color: 1, rnd: 1, speed: 1, react: 1, g: "radial-gradient(circle at 30% 50%,var(--accent) 0 12%,#0000 30%)" },
  { v: 8, name: "Ondas", color: 1, rnd: 1, speed: 1, react: 1, g: "repeating-radial-gradient(circle at 30% 50%,#0000 0 8px,var(--accent) 9px 11px,#0000 12px 20px)" },
  { v: 9, name: "Línea reactiva", color: 1, rnd: 1, speed: 1, react: 1, g: "linear-gradient(90deg,#0000 30%,var(--accent) 45% 55%,#0000 70%)" },
  { v: 17, name: "Superar", react: 1, surmount: 1, speed: 1, g: "repeating-radial-gradient(circle at 70% 50%,#0000 0 6px,#30d158 7px 9px,#0000 10px 16px)" },
  { v: 10, name: "Estrellas", color: 1, rnd: 1, speed: 1, g: "radial-gradient(circle at 20% 40%,#fff 0 2px,#0000 3px),radial-gradient(circle at 60% 70%,var(--accent) 0 2px,#0000 3px),radial-gradient(circle at 80% 30%,#fff 0 2px,#0000 3px)" },
  { v: 15, name: "Era digital", color: 1, rnd: 1, speed: 1, g: "repeating-linear-gradient(180deg,var(--accent) 0 3px,#0000 3px 9px)" },
  { v: 11, name: "Florecer", forced: 1, speed: 1, g: "radial-gradient(circle at 30% 50%,#bf5af2,#0000 40%),radial-gradient(circle at 70% 50%,#ff9f0a,#0000 40%)" },
  { v: 13, name: "Huracán", color: 1, rnd: 1, speed: 1, g: "conic-gradient(from 90deg,var(--accent),#0000,var(--accent),#0000,var(--accent))" },
  { v: 14, name: "Acumular", color: 1, rnd: 1, speed: 1, g: "linear-gradient(90deg,var(--accent) 60%,#0000 60%)" },
  { v: 16, name: "Visor", color: 1, rnd: 1, g: "linear-gradient(90deg,#0000 35%,var(--accent) 50%,#0000 65%)" },
  { v: 20, name: "Personalizado", custom: 1, g: "linear-gradient(90deg,#ff2d55 0 20%,#ffd60a 0 40%,#30d158 0 60%,#0a84ff 0 80%,#bf5af2 0)" },
];
const MODE = Object.fromEntries(MODES.map((m) => [m.v, m]));
const SURMOUNT = [[1, "Rojo", [255, 45, 85]], [2, "Amarillo", [255, 214, 10]], [3, "Verde", [48, 209, 88]], [4, "Azul", [10, 132, 255]]];
const SPEED_FACTOR = [2.4, 1.9, 1.5, 1.15, 0.85, 0.6]; // índice = valor en el cable (0 rápido)

/* ---------------------------------------------------------------- estado */
let S = null;          // estado del servidor
let keys = [];         // teclas visibles
let keyEls = new Map();
let view = "light";
let tool = "brush";
let brush = [255, 45, 85];
let selKey = null;
const hits = [];       // eventos reactivos {x,y,t,id}
let lastUserHit = 0;

const hex = (c) => "#" + c.map((x) => x.toString(16).padStart(2, "0")).join("");
const unhex = (h) => { h = h.replace("#", ""); if (h.length === 3) h = [...h].map((x) => x + x).join(""); return [0, 2, 4].map((i) => parseInt(h.substr(i, 2), 16) || 0); };

function toast(msg, ms = 2400) {
  const t = el("div", { class: "toast" }, msg);
  $("#toasts").append(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 320); }, ms);
}

/* throttle con envío final garantizado */
function throttle(fn, ms) {
  let last = 0, timer = null, args = null;
  return (...a) => {
    args = a;
    const now = performance.now();
    if (now - last >= ms) { last = now; fn(...args); }
    else if (!timer) timer = setTimeout(() => { timer = null; last = performance.now(); fn(...args); }, ms - (now - last));
  };
}

/* ---------------------------------------------------------------- sync UI */
let pending = 0;
function setSync(busy, ms) {
  const s = $("#sync");
  s.classList.toggle("busy", busy);
  if (busy) s.textContent = "Aplicando…";
  else if (S && S.device.connected) s.innerHTML = `<b>●</b> Sincronizado${ms != null ? ` · ${ms} ms` : ""}`;
  else s.textContent = "Se aplicará al conectar";
}
async function send(path, body) {
  pending++; setSync(true);
  try { return await api(path, body); }
  catch (e) { toast("Error: " + e.message); }
  finally { if (--pending === 0) setTimeout(() => !pending && setSync(false), 120); }
}

/* ---------------------------------------------------------------- teclado */
function buildKeyboard() {
  keys = S.numpad ? S.layout.full : S.layout.tkl;
  const kb = $("#kb");
  const ids = new Set(keys.map((k) => k.id));
  for (const [id, n] of keyEls) if (!ids.has(id)) { n.style.opacity = 0; setTimeout(() => n.remove(), 400); keyEls.delete(id); }
  for (const k of keys) {
    let n = keyEls.get(k.id);
    if (!n) {
      n = el("div", { class: "key" + (k.label.length > 3 ? " small" : ""), "data-id": k.id }, el("div", { class: "cap" }, k.label));
      n._k = k;
      kb.append(n);
      keyEls.set(k.id, n);
    }
    n._k = k;
    n.style.left = `calc(var(--u) * ${k.x})`;
    n.style.top = `calc(var(--u) * ${k.y})`;
    n.style.width = `calc(var(--u) * ${k.w})`;
    n.style.height = `var(--u)`;
  }
  layoutSize();
  renderTags();
}
function layoutSize() {
  const W = S.numpad ? 22.5 : 18.25, H = 6.25;
  const wrap = $("#kbwrap");
  const avail = wrap.clientWidth - parseFloat(getComputedStyle(wrap).paddingLeft) * 2;
  const maxH = window.innerHeight * 0.42;
  const u = Math.max(22, Math.min(avail / W, maxH / H, 62));
  document.documentElement.style.setProperty("--u", u + "px");
  $("#kb").style.height = u * H + "px";
  $("#kb").style.width = u * W + "px";
  $("#kb").style.margin = "0 auto";
}
window.addEventListener("resize", () => S && layoutSize());

/* ---------------------------------------------------------------- motor de previsualización */
function hsv(h, s = 1, v = 1) {
  h = ((h % 1) + 1) % 1;
  const i = Math.floor(h * 6), f = h * 6 - i, p = v * (1 - s), q = v * (1 - f * s), t = v * (1 - (1 - f) * s);
  const [r, g, b] = [[v, t, p], [q, v, p], [p, v, t], [p, q, v], [t, p, v], [v, p, q]][i % 6];
  return [r * 255, g * 255, b * 255];
}
const rnd = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const scale = (c, k) => [c[0] * k, c[1] * k, c[2] * k];

function fxColor(k, t, e) {
  const m = MODE[e.mode] || MODE[6];
  const f = SPEED_FACTOR[e.speed] ?? 1;
  const cx = k.x + k.w / 2, cy = k.y + 0.5;
  const W = S.numpad ? 22.5 : 18.25;
  const multi = m.forced || (m.rnd && e.random);
  const base = m.surmount ? (SURMOUNT.find((s) => s[0] === e.surmount) || SURMOUNT[0])[2] : e.color;
  const tint = (h, v = 1) => (multi ? hsv(h, 1, v) : scale(base, v));
  const dirSign = e.direction === 1 || e.direction === 3 ? -1 : 1;
  const ccx = cx - W / 2, ccy = cy - 3.1, d = Math.hypot(ccx, ccy * 1.6);
  switch (e.mode) {
    case 6: return multi ? hsv(cx / W) : base;
    case 5: { const v = Math.pow(Math.sin(t * f * 1.3), 2); return multi ? hsv(Math.floor(t * f * 1.3 / Math.PI) * 0.17, 1, v) : scale(base, v); }
    case 2: case 1: { const h = cx * (e.mode === 1 ? 0.075 : 0.03) * dirSign - t * f * 0.3; return multi ? hsv(h) : scale(base, 0.25 + 0.75 * (0.5 + 0.5 * Math.sin(h * 6.283))); }
    case 3: { const h = Math.atan2(ccy, ccx) / 6.283 + t * f * 0.25 * dirSign; return multi ? hsv(h) : scale(base, 0.5 + 0.5 * Math.sin(h * 6.283)); }
    case 4: return hsv(t * f * 0.09);
    case 12: { const h = cy * 0.12 * dirSign - t * f * 0.3; return multi ? hsv(h) : scale(base, 0.25 + 0.75 * (0.5 + 0.5 * Math.sin(h * 6.283))); }
    case 18: return hsv(d * 0.07 - t * 0.35);
    case 13: { const a = Math.atan2(ccy, ccx) + d * 0.45 - t * f * 2.4; const v = Math.pow(0.5 + 0.5 * Math.sin(a * 2), 3); return tint(a / 6.283 + t * 0.05, v); }
    case 14: { const p = (t * f * 0.22) % 1.25; return cx / W < p ? tint(cx / W) : [0, 0, 0]; }
    case 16: { const pos = (0.5 + 0.5 * Math.sin(t * 1.6)) * W; const v = Math.exp(-((cx - pos) ** 2) / 3); return tint(pos / W, v); }
    case 10: case 15: {
      const slow = e.mode === 15 ? 0.45 : 1, seed = rnd(k.led + 1), per = 2.2 / (f * slow);
      const ph = ((t / per + seed * 7) % 1); const v = ph < 0.25 ? Math.sin(ph / 0.25 * Math.PI) : 0;
      return tint(rnd(k.led + Math.floor(t / per + seed * 7)), v);
    }
    case 11: { const v = 0.6 + 0.4 * Math.sin(t * f + rnd(k.led) * 6); return hsv(rnd(k.led) + t * f * 0.05, 1, v); }
    case 7: case 8: case 9: case 17: {
      let v = 0, hue = 0;
      for (const h of hits) {
        const age = t - h.t;
        let a = 0;
        if (e.mode === 7) a = h.id === k.id ? Math.max(0, 1 - age * f * 0.7) : 0;
        else if (e.mode === 9) a = Math.abs(cy - h.y) < 0.6 ? Math.exp(-((Math.abs(cx - h.x) - age * 14 * f) ** 2) / 0.8) : 0;
        else { const dd = Math.hypot(cx - h.x, (cy - h.y) * 1.2); a = Math.exp(-((dd - age * 10 * f) ** 2) / 0.9) * Math.max(0, 1 - age * 0.6); }
        if (a > v) { v = a; hue = h.hue; }
      }
      return multi ? hsv(hue, 1, v) : scale(base, v);
    }
    case 20: return S.slots[S.slot].colors[k.led] || [0, 0, 0];
  }
  return base;
}

let lastFrame = 0;
function frame(now) {
  requestAnimationFrame(frame);
  if (!S || document.hidden) return;
  const t = now / 1000;
  const e = S.effect;
  // demo de efectos reactivos si el usuario no pulsa nada
  if (MODE[e.mode]?.react && view === "light" && t - lastUserHit > 3 && t - (hits.at(-1)?.t || 0) > 0.9) {
    const k = keys[Math.floor(Math.random() * keys.length)];
    hit(k, t, false);
  }
  while (hits.length && t - hits[0].t > 4) hits.shift();
  const br = view === "keys" ? 0.35 : e.brightness / 4;
  for (const k of keys) {
    const n = keyEls.get(k.id);
    let c;
    if (view === "paint") c = S.slots[S.slot].colors[k.led] || [0, 0, 0];
    else if (view === "keys") c = S.keymap[k.km] || (S.winlock && k.id === "lwin") ? [255, 255, 255] : [110, 120, 140];
    else if (view === "macros") {
      const mi = macroIndexOf(S.keymap[k.km]);
      const acc = getAccent();
      c = mi >= 0 ? (mi === curMacro ? acc : [235, 235, 245]) : pickMacro != null ? [150, 160, 180] : [80, 86, 100];
      if (mi >= 0 && mi === playingMacro) c = scale(acc, 0.55 + 0.45 * Math.sin(t * 14));
    }
    else c = scale(fxColor(k, t, e), br);
    const floor = 34; // las teclas apagadas siguen siendo legibles
    const r = Math.max(floor, c[0] | 0), g = Math.max(floor, c[1] | 0), b = Math.max(floor + 6, c[2] | 0);
    const v = `${r},${g},${b}`;
    if (n._c !== v) { n.style.setProperty("--c", v); n._c = v; }
  }
  lastFrame = now;
}
function hit(k, t, user = true) {
  hits.push({ x: k.x + k.w / 2, y: k.y + 0.5, t, id: k.id, hue: Math.random() });
  if (user) lastUserHit = t;
}

/* ---------------------------------------------------------------- acento */
let accentNow = [255, 45, 85];
const getAccent = () => accentNow;
function setAccent(c) {
  const [r, g, b] = c;
  const lum = Math.max(r, g, b) < 40 ? [255, 45, 85] : c;
  accentNow = lum;
  document.documentElement.style.setProperty("--accent-rgb", lum.join(","));
  document.documentElement.style.setProperty("--accent", hex(lum.map((x) => x | 0)));
}

/* ---------------------------------------------------------------- pestañas */
function moveInd() {
  const b = $("#tabs button.active"), ind = $("#tabind");
  ind.style.left = b.offsetLeft + "px";
  ind.style.width = b.offsetWidth + "px";
}
function setView(v) {
  view = v;
  $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === v));
  $$(".view").forEach((x) => x.classList.toggle("active", x.dataset.view === v));
  $("#kb").classList.toggle("paint", v === "paint");
  $("#kb").classList.toggle("remap", v === "keys");
  if (v !== "macros") { setPick(null); stopRecording(); }
  if (v === "auto") loadApps();
  moveInd();
  if (v === "paint" && S.effect.mode !== 20) {
    S.effect.mode = 20;
    send("/api/effect", { mode: 20 });
    renderLight();
    toast("Modo Personalizado activado en el teclado");
  }
  if (v !== "keys") selectKey(null);
  renderTags();
}
$$("#tabs button").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));

/* ---------------------------------------------------------------- Iluminación */
const pushEffect = throttle((patch) => send("/api/effect", patch), 45);
function effectPatch(p) {
  Object.assign(S.effect, p);
  renderLight();
  pushEffect({ ...S.effect });
}

function renderEffects() {
  const g = $("#effects");
  g.innerHTML = "";
  for (const m of MODES) {
    g.append(el("button", { class: "fx", "data-v": m.v, onclick: () => {
      const p = { mode: m.v };
      if (m.dir === "lr" && ![0, 1].includes(S.effect.direction)) p.direction = 0;
      if (m.dir === "ud" && ![2, 3].includes(S.effect.direction)) p.direction = 2;
      if (m.forced) p.random = true;
      if (m.v === 6) p.random = false; // Estático: un solo color por defecto
      effectPatch(p);
    } }, el("div", { class: "sw", style: `background:${m.g};background-size:${m.g.startsWith("linear") || m.g.startsWith("repeating-linear") ? "200% 100%" : "100% 100%"}` }), el("span", {}, m.name)));
  }
}
function rangeFill(inp) { inp.style.setProperty("--p", (inp.value - inp.min) / (inp.max - inp.min) * 100 + "%"); }

function renderLight() {
  const e = S.effect, m = MODE[e.mode] || MODE[6];
  $$("#effects .fx").forEach((b) => b.classList.toggle("active", +b.dataset.v === e.mode));
  const br = $("#bright"); br.value = e.brightness; rangeFill(br);
  $("#v-bright").textContent = e.brightness === 0 ? "Apagado" : `${e.brightness * 25}%`;
  const sp = $("#speed"); sp.value = 5 - e.speed; rangeFill(sp);
  $("#v-speed").textContent = `${6 - e.speed} / 6`;
  $("#c-speed").classList.toggle("disabled", !m.speed);
  $("#c-dir").classList.toggle("disabled", !m.dir);
  $("#c-color").classList.toggle("disabled", !m.color);
  $("#c-surmount").style.display = m.surmount ? "" : "none";
  $("#c-color").style.display = m.surmount ? "none" : "";
  // dirección
  const dirs = m.dir === "ud" ? [[2, "↑ Arriba"], [3, "↓ Abajo"]] : [[0, "← Izquierda"], [1, "Derecha →"]];
  const dg = $("#dir"); dg.innerHTML = "";
  for (const [v, l] of dirs) dg.append(el("button", { class: e.direction === v ? "active" : "", onclick: () => effectPatch({ direction: v }) }, l));
  // superar
  const sg = $("#surmount"); sg.innerHTML = "";
  for (const [v, l] of SURMOUNT) sg.append(el("button", { class: e.surmount === v ? "active" : "", onclick: () => effectPatch({ surmount: v }) }, l));
  // color
  renderSwatches($("#fxswatches"), e.random && m.rnd ? null : e.color, (c) => effectPatch({ color: c, random: false }), m.rnd ? () => effectPatch({ random: true }) : null, e.random && m.rnd);
  setAccent(m.surmount ? (SURMOUNT.find((s) => s[0] === e.surmount) || SURMOUNT[0])[2] : e.color);
}
$("#bright").addEventListener("input", (ev) => effectPatch({ brightness: +ev.target.value }));
$("#speed").addEventListener("input", (ev) => effectPatch({ speed: 5 - +ev.target.value }));

function renderSwatches(box, cur, onPick, onRainbow, rainbowOn) {
  box.innerHTML = "";
  if (onRainbow) box.append(el("button", { class: "swatch rainbow" + (rainbowOn ? " active" : ""), title: "Multicolor", onclick: onRainbow }));
  const curHex = cur ? hex(cur) : "";
  for (const s of S.swatches) {
    box.append(el("button", { class: "swatch" + (s.toLowerCase() === curHex ? " active" : ""), style: `--c:${s}`, title: s, onclick: () => onPick(unhex(s)) }));
  }
  const inp = el("input", { type: "color", value: cur ? curHex : "#ffffff" });
  const live = throttle((v) => onPick(unhex(v)), 40);
  inp.addEventListener("input", (ev) => live(ev.target.value));
  box.append(el("label", { class: "picker", title: "Color personalizado" }, "+", inp));
  const hx = el("input", { class: "hex", value: cur ? curHex.toUpperCase() : "", placeholder: "#RRGGBB", maxlength: 7 });
  hx.addEventListener("change", () => { if (/^#?[0-9a-f]{6}$/i.test(hx.value.trim())) onPick(unhex(hx.value.trim())); else hx.value = curHex.toUpperCase(); });
  box.append(hx);
}

/* ---------------------------------------------------------------- Por tecla */
function renderSlots() {
  const box = $("#slots");
  box.innerHTML = "";
  S.slots.forEach((s, i) => {
    const mini = el("div", { class: "mini" });
    for (const k of S.layout.tkl.filter((k) => k.y > 1 && k.y < 4).slice(0, 36)) {
      const c = s.colors[k.led];
      mini.append(el("i", { style: `background:rgb(${Math.max(25, c[0])},${Math.max(25, c[1])},${Math.max(28, c[2])})` }));
    }
    const nm = el("span", { class: "nm" }, s.name);
    const b = el("button", { class: "slot" + (i === S.slot ? " active" : ""), onclick: () => { if (i !== S.slot || S.effect.mode !== 20) selectSlot(i); } }, mini, nm);
    b.addEventListener("dblclick", () => {
      nm.contentEditable = "true"; nm.focus();
      document.getSelection().selectAllChildren(nm);
      const done = () => { nm.contentEditable = "false"; const v = nm.textContent.trim().slice(0, 24); if (v && v !== s.name) { s.name = v; send("/api/slot/rename", { index: i, name: v }); } nm.textContent = s.name; };
      nm.addEventListener("blur", done, { once: true });
      nm.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); nm.blur(); } ev.stopPropagation(); });
    });
    box.append(b);
  });
}
function selectSlot(i) {
  S.slot = i; S.effect.mode = 20;
  send("/api/slot", { index: i });
  renderSlots(); renderLight();
}
let paintBuf = {};
const flushPaint = throttle(() => { const set = paintBuf; paintBuf = {}; if (Object.keys(set).length) send("/api/colors", { slot: S.slot, set }); }, 35);
let miniTimer = null;
function paintKey(k) {
  const cols = S.slots[S.slot].colors;
  if (tool === "pick") { brush = cols[k.led].slice(); tool = "brush"; renderTools(); renderBrush(); toast(`Color ${hex(brush).toUpperCase()} seleccionado`); return; }
  const c = tool === "erase" ? [0, 0, 0] : brush.slice();
  if (cols[k.led].join() === c.join()) return;
  cols[k.led] = c;
  paintBuf[k.led] = c;
  flushPaint();
  clearTimeout(miniTimer); miniTimer = setTimeout(renderSlots, 250);
}
function fillAll(c) {
  const cols = S.slots[S.slot].colors;
  const set = {};
  for (const k of keys) { cols[k.led] = c.slice(); set[k.led] = c; }
  send("/api/colors", { slot: S.slot, set });
  renderSlots();
}
function renderTools() { $$("#tools .tool").forEach((b) => b.classList.toggle("active", b.dataset.tool === tool)); }
$$("#tools .tool").forEach((b) => b.addEventListener("click", () => { tool = b.dataset.tool; renderTools(); }));
function renderBrush() { renderSwatches($("#brushswatches"), brush, (c) => { brush = c; tool = tool === "erase" ? "brush" : tool; renderTools(); renderBrush(); }); }
$("#fillall").addEventListener("click", () => fillAll(brush));
$("#clearall").addEventListener("click", () => fillAll([0, 0, 0]));

/* ---------------------------------------------------------------- Teclas (remapeo) */
const recEq = (a, b) => a && b && a[0] === b[0] && a[1] === b[1] && a[2] === b[2];
const factoryRec = (km) => S.factoryKeymap.slice(km * 3, km * 3 + 3);
const MACRO_BASE = 0x68; // F13
const macroIndexOf = (rec) => (rec && rec[0] === 2 && rec[1] === 2 && rec[2] >= MACRO_BASE && rec[2] < MACRO_BASE + 12 ? rec[2] - MACRO_BASE : -1);
function recName(rec) {
  const mi = macroIndexOf(rec);
  if (mi >= 0) return "⚡ " + (S.macros[mi]?.name || `Macro ${mi + 1}`);
  const c = S.catalog.find((x) => recEq(x.rec, rec));
  if (c) return c.name;
  if (rec[0] === 5 && rec[1] === 2) return "Fn";
  return `0x${rec.map((x) => x.toString(16).padStart(2, "0")).join("")}`;
}
function renderTags() {
  for (const [, n] of keyEls) {
    n.querySelector(".tag")?.remove();
    n.classList.toggle("sel", view === "keys" && selKey && n._k.id === selKey.id);
    const r = S.keymap[n._k.km];
    const show = view === "keys" ? r : view === "macros" && macroIndexOf(r) >= 0 ? r : null;
    if (show) n.querySelector(".cap").append(el("span", { class: "tag" }, recName(show)));
  }
}
function selectKey(k) {
  selKey = k;
  renderTags();
  const body = $("#remapbody");
  body.innerHTML = "";
  if (!k) {
    body.append(el("div", { class: "remap-empty" },
      el("div", {}, "Selecciona una tecla del teclado de arriba"),
      el("small", { style: "color:var(--faint)" }, "La reasignación se guarda en la memoria del teclado")));
    return;
  }
  const cur = S.keymap[k.km] || factoryRec(k.km);
  body.append(el("div", { class: "row", style: "justify-content:space-between;margin-bottom:10px" },
    el("div", {}, el("b", {}, k.label || "Espacio"), el("span", { style: "color:var(--muted)" }, "  →  " + recName(cur))),
    el("button", { class: "btn", onclick: () => assign(k, null) }, "Restaurar")));
  const search = el("input", { class: "search", placeholder: "Buscar función… (ej. Volumen, F13, Ctrl)" });
  const cat = el("div", { class: "catalog" });
  const draw = () => {
    cat.innerHTML = "";
    const q = search.value.trim().toLowerCase();
    const groups = {};
    const macroItems = S.macros.map((m, i) => m && { group: "Macros", name: "⚡ " + m.name, rec: [2, 2, MACRO_BASE + i] }).filter(Boolean);
    for (const it of [...macroItems, ...S.catalog]) if (!q || it.name.toLowerCase().includes(q) || it.group.toLowerCase().includes(q)) (groups[it.group] ||= []).push(it);
    for (const [g, items] of Object.entries(groups)) {
      cat.append(el("h4", {}, g));
      const chips = el("div", { class: "chips" });
      for (const it of items) chips.append(el("button", { class: "chip" + (recEq(it.rec, cur) ? " cur" : ""), onclick: () => assign(k, it.rec) }, it.name));
      cat.append(chips);
    }
  };
  search.addEventListener("input", draw);
  search.addEventListener("keydown", (ev) => ev.stopPropagation());
  body.append(search, cat);
  draw();
}
function assign(k, rec) {
  if (!rec || recEq(rec, factoryRec(k.km))) delete S.keymap[k.km];
  else S.keymap[k.km] = rec;
  send("/api/keymap", { keymap: S.keymap });
  selectKey(k); renderRemapList();
}
function renderRemapList() {
  const box = $("#remaplist");
  box.innerHTML = "";
  const all = S.layout.full;
  const entries = Object.entries(S.keymap);
  if (!entries.length) box.append(el("span", { class: "note" }, "Ninguna. Todas las teclas tienen su función original."));
  for (const [km, rec] of entries) {
    const k = all.find((x) => x.km === +km);
    box.append(el("button", { class: "chip", onclick: () => { if (k) { setView("keys"); selectKey(k); } } }, `${k ? k.label || "Espacio" : km} → ${recName(rec)}`));
  }
}
$("#resetkeys").addEventListener("click", () => { S.keymap = {}; send("/api/keymap", { keymap: {} }); selectKey(selKey); renderRemapList(); toast("Teclas restauradas"); });

/* ---------------------------------------------------------------- interacción con el teclado */
let dragging = false, lastPt = null;
$("#kb").addEventListener("pointerdown", (ev) => {
  const n = ev.target.closest(".key"); if (!n) return;
  const k = n._k;
  if (view === "paint") { dragging = tool !== "pick"; lastPt = [ev.clientX, ev.clientY]; paintKey(k); $("#kb").setPointerCapture(ev.pointerId); }
  else if (view === "keys") selectKey(k);
  else if (view === "macros" && pickMacro != null) assignMacroKey(k);
  else hit(k, performance.now() / 1000);
  n.classList.add("pressed"); setTimeout(() => n.classList.remove("pressed"), 140);
});
$("#kb").addEventListener("pointermove", (ev) => {
  if (!dragging) return;
  // interpola el trazo: un movimiento rápido no se salta teclas
  const [x0, y0] = lastPt || [ev.clientX, ev.clientY];
  const u = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--u")) || 40;
  const steps = Math.max(1, Math.ceil(Math.hypot(ev.clientX - x0, ev.clientY - y0) / (u * 0.25)));
  for (let i = 1; i <= steps; i++) {
    const n = document.elementFromPoint(x0 + (ev.clientX - x0) * i / steps, y0 + (ev.clientY - y0) * i / steps)?.closest(".key");
    if (n) paintKey(n._k);
  }
  lastPt = [ev.clientX, ev.clientY];
});
window.addEventListener("pointerup", () => { dragging = false; });

const CODE2ID = {
  Escape: "esc", Backquote: "grave", Minus: "minus", Equal: "equal", Backspace: "bksp", Tab: "tab",
  BracketLeft: "lbr", BracketRight: "rbr", Backslash: "bslash", CapsLock: "caps", Semicolon: "semi", Quote: "quote",
  Enter: "enter", ShiftLeft: "lshift", ShiftRight: "rshift", Comma: "comma", Period: "dot", Slash: "slash",
  ControlLeft: "lctrl", MetaLeft: "lwin", AltLeft: "lalt", Space: "space", AltRight: "ralt", ContextMenu: "menu",
  ControlRight: "rctrl", PrintScreen: "prt", ScrollLock: "scr", Pause: "pause", Insert: "ins", Home: "home",
  PageUp: "pgup", Delete: "del", End: "end", PageDown: "pgdn", ArrowUp: "up", ArrowLeft: "left", ArrowDown: "down",
  ArrowRight: "right", NumLock: "numlk", NumpadDivide: "pslash", NumpadMultiply: "pstar", NumpadSubtract: "pminus",
  NumpadAdd: "pplus", NumpadEnter: "penter", NumpadDecimal: "pdot", Numpad0: "p0",
};
function codeToId(code) {
  if (CODE2ID[code]) return CODE2ID[code];
  let m;
  if ((m = code.match(/^Key([A-Z])$/))) return m[1].toLowerCase();
  if ((m = code.match(/^Digit(\d)$/))) return m[1];
  if ((m = code.match(/^F(\d+)$/))) return "f" + m[1];
  if ((m = code.match(/^Numpad(\d)$/))) return "p" + m[1];
  return null;
}
window.addEventListener("keydown", (ev) => {
  if (recording || captureKey) { onRecordKey(ev, false); return; }
  if (ev.target.matches("input, textarea, select, [contenteditable=true]")) return;
  const n = keyEls.get(codeToId(ev.code));
  if (n) { n.classList.add("pressed"); hit(n._k, performance.now() / 1000); }
  if (view === "paint") {
    const k = ev.key.toLowerCase();
    if (k === "b" && !n) { tool = "brush"; renderTools(); }
  }
});
window.addEventListener("keyup", (ev) => {
  if (recording) onRecordKey(ev, true);
  keyEls.get(codeToId(ev.code))?.classList.remove("pressed");
});

/* ---------------------------------------------------------------- Ajustes */
$("#numpad").addEventListener("change", (ev) => { S.numpad = ev.target.checked; send("/api/settings", { numpad: S.numpad }); buildKeyboard(); });
$("#import").addEventListener("click", async () => {
  const r = await send("/api/import", {});
  if (!r) return;
  S.slots = r.state.slots; renderSlots();
  toast(r.imported ? `${r.imported} perfiles importados del programa original` : "No se encontraron perfiles del programa original");
});
$("#importfile").addEventListener("change", async (ev) => {
  const f = ev.target.files[0]; if (!f) return;
  const buf = await f.arrayBuffer();
  const text = new TextDecoder("windows-1252").decode(buf);
  const r = await send("/api/import", { text });
  if (r) { S.slots = r.state.slots; renderSlots(); toast(`${r.imported} perfiles cargados de ${f.name}`); }
  ev.target.value = "";
});
$("#export").addEventListener("click", async () => {
  const r = await fetch("/api/export", { headers: { "X-Token": TOKEN } });
  const blob = await r.blob();
  const a = el("a", { href: URL.createObjectURL(blob), download: "UserDengColor_0.userd" });
  document.body.append(a); a.click(); a.remove();
  toast("Perfiles exportados en formato del programa original");
});
$("#reset").addEventListener("click", async () => {
  if (!confirm("¿Restaurar el efecto por defecto y todas las teclas a su función de fábrica?")) return;
  await send("/api/reset", {});
  Object.assign(S, await api("/api/state"));
  renderAll();
  toast("Valores de fábrica restaurados (macros, escenas y perfiles se conservan)");
});

function renderDevice() {
  const d = S.device, on = d.connected;
  const p = $("#devpill");
  p.classList.toggle("on", on); p.classList.toggle("off", !on);
  $("#devtext").textContent = on ? "K552 conectado" : "Buscando teclado…";
  const info = $("#devinfo"); info.innerHTML = "";
  const rows = on
    ? [["Estado", "Conectado"], ["Modelo", d.info.name || "K552 RGB"], ["USB", `VID ${d.info.vid} · PID ${d.info.pid}`], ["Firmware", d.info.fw], ["Canal", "HID vendor 0xFF1C (sin driver)"]]
    : [["Estado", "No detectado"], ["Ayuda", "Conecta el teclado por USB. Los cambios se aplicarán al conectarlo."], ...(d.error ? [["Último error", d.error]] : [])];
  for (const [a, b] of rows) info.append(el("span", {}, a), el("div", {}, b));
  setSync(pending > 0);
}

/* ---------------------------------------------------------------- eventos del servidor */
function connectEvents() {
  const es = new EventSource("/api/events?t=" + encodeURIComponent(TOKEN));
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.type === "device") {
      const was = S.device.connected;
      S.device.connected = ev.connected;
      if (ev.info) S.device.info = ev.info;
      S.device.error = ev.error || "";
      renderDevice();
      if (ev.connected && !was) toast("Teclado conectado — configuración aplicada");
      if (!ev.connected && was) toast("Teclado desconectado");
    } else if (ev.type === "hello") {
      if (ev.connected !== S.device.connected) { S.device.connected = ev.connected; renderDevice(); }
    } else if (ev.type === "synced") {
      if (!pending) setSync(false, ev.ms);
    } else if (ev.type === "macro") {
      playingMacro = ev.playing ? ev.index : playingMacro === ev.index ? null : playingMacro;
      renderHeaderPills(); renderMacroList();
    } else if (ev.type === "macro_error") {
      toast("La macro se detuvo: " + ev.error, 4000);
    } else if (ev.type === "runtime") {
      if (S.runtime !== ev.source) { S.runtime = ev.source; renderHeaderPills(); renderRules(); }
    }
  };
  es.onerror = () => { es.close(); setTimeout(connectEvents, 1500); };
}
setInterval(() => api("/api/ping", {}).catch(() => {}), 2000);

/* ================================================================ v2 */

/* ---------------------------------------------------------------- Escenas */
function renderScenes() {
  const box = $("#scenes");
  box.innerHTML = "";
  S.scenes.forEach((s, i) => {
    const m = MODE[s.effect.mode] || MODE[6];
    const col = m.custom ? "#bf5af2" : hex(s.effect.color);
    box.append(el("div", { class: "scene", title: m.name },
      el("span", { class: "dotc", style: `background:${col};color:${col}` }),
      el("button", { class: "apply", onclick: () => applyScene(i) }, s.name),
      el("button", { class: "x", title: "Borrar escena", onclick: () => { S.scenes.splice(i, 1); saveScenes(); toast("Escena borrada"); } }, "×")));
  });
  const add = el("button", { class: "btn sm", onclick: () => {
    const inp = el("input", { class: "field", style: "height:34px;width:200px", maxlength: 32,
      value: `${MODE[S.effect.mode]?.name || "Escena"} ${S.scenes.length + 1}` });
    const ok = () => {
      const name = inp.value.trim();
      if (!name) return renderScenes();
      S.scenes.push({ name, effect: { ...S.effect }, slot: S.slot });
      saveScenes(); toast(`Escena “${name}” guardada`);
    };
    inp.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter") ok(); if (e.key === "Escape") renderScenes(); });
    add.replaceWith(inp, el("button", { class: "btn sm primary", onclick: ok }, "Guardar"),
      el("button", { class: "btn sm", onclick: renderScenes }, "Cancelar"));
    inp.focus(); inp.select();
  } }, "+ Guardar efecto actual");
  box.append(add);
}
function saveScenes() { send("/api/scenes", { scenes: S.scenes }); renderScenes(); renderRules(); }
async function applyScene(i) {
  await send("/api/scene/apply", { index: i });
  S.effect = { ...S.scenes[i].effect }; S.slot = S.scenes[i].slot ?? S.slot;
  renderLight(); renderSlots(); toast(`Escena “${S.scenes[i].name}” aplicada`);
}

/* ---------------------------------------------------------------- Patrones */
$$("#patterns [data-p]").forEach((b) => b.addEventListener("click", () => {
  const p = b.dataset.p, cols = S.slots[S.slot].colors, set = {};
  const W = S.numpad ? 22.5 : 18.25, g2 = unhex($("#grad2").value);
  for (const k of keys) {
    const cx = (k.x + k.w / 2) / W, cy = (k.y + 0.5) / 6.25;
    let c;
    if (p === "rainbow-h") c = hsv(cx * 0.85).map(Math.round);
    else if (p === "rainbow-v") c = hsv(cy * 0.85).map(Math.round);
    else if (p === "gradient") c = brush.map((v, i) => Math.round(v + (g2[i] - v) * cx));
    else if (p === "random") c = hsv(Math.random()).map(Math.round);
    else if (p === "wasd") c = ["w", "a", "s", "d"].includes(k.id) ? brush.slice() : ["space", "lshift", "lctrl", "q", "e", "r", "f"].includes(k.id) ? g2 : cols[k.led].map((v) => v >> 2);
    cols[k.led] = c; set[k.led] = c;
  }
  send("/api/colors", { slot: S.slot, set });
  renderSlots();
}));
$("#grad2").addEventListener("input", (ev) => ev.target.parentElement.style.setProperty("--c", ev.target.value));

/* ---------------------------------------------------------------- Modo juego */
$("#winlock").addEventListener("change", (ev) => {
  S.winlock = ev.target.checked;
  send("/api/settings", { winlock: S.winlock });
  renderHeaderPills();
  toast(S.winlock ? "Modo juego: tecla Windows desactivada" : "Tecla Windows activada");
});

/* ---------------------------------------------------------------- Macros */
let curMacro = 0, pickMacro = null, playingMacro = null;
let recording = false, captureKey = false, recLast = 0;
let draft = null; // macro en edición (copia)

const CODE_LABEL = {
  ShiftLeft: "Shift izq", ShiftRight: "Shift der", ControlLeft: "Ctrl izq", ControlRight: "Ctrl der",
  AltLeft: "Alt", AltRight: "Alt Gr", MetaLeft: "Win", MetaRight: "Win der", Space: "Espacio", Enter: "Enter",
  Backspace: "Retroceso", Escape: "Esc", Tab: "Tab", CapsLock: "Bloq Mayús", ArrowUp: "↑", ArrowDown: "↓",
  ArrowLeft: "←", ArrowRight: "→", Delete: "Supr", Insert: "Insert", Home: "Inicio", End: "Fin",
  PageUp: "Re Pág", PageDown: "Av Pág", Backquote: "`", Minus: "-", Equal: "=", BracketLeft: "[",
  BracketRight: "]", Backslash: "\\", Semicolon: ";", Quote: "'", Comma: ",", Period: ".", Slash: "/",
  ContextMenu: "Menú", PrintScreen: "Impr Pant", ScrollLock: "Bloq Despl", Pause: "Pausa", NumLock: "Bloq Num",
};
function codeLabel(code) {
  if (CODE_LABEL[code]) return CODE_LABEL[code];
  let m;
  if ((m = code.match(/^Key(.)$/))) return m[1];
  if ((m = code.match(/^Digit(.)$/))) return m[1];
  if ((m = code.match(/^Numpad(.+)$/))) return "Num " + m[1];
  return code;
}
const macroKeys = (i) => Object.entries(S.keymap).filter(([, r]) => macroIndexOf(r) === i)
  .map(([km]) => S.layout.full.find((k) => k.km === +km)).filter(Boolean);

function renderMacroList() {
  const box = $("#mlist");
  box.innerHTML = "";
  S.macros.forEach((m, i) => {
    const ks = m ? macroKeys(i) : [];
    box.append(el("button", { class: `mitem${i === curMacro ? " active" : ""}${m ? "" : " empty"}${i === playingMacro ? " playing" : ""}`, onclick: () => { curMacro = i; draft = null; setPick(null); stopRecording(); renderMacros(); } },
      el("span", { class: "num" }, String(i + 1)),
      el("span", { class: "mn" }, m ? m.name : "Vacía"),
      el("span", { class: "mk" }, m ? (ks.length ? ks.map((k) => k.label || "Espacio").join(", ") : "sin tecla") : "")));
  });
}

function renderMacroEditor() {
  const box = $("#meditor");
  box.innerHTML = "";
  const i = curMacro, saved = S.macros[i];
  if (!draft) draft = saved ? JSON.parse(JSON.stringify(saved)) : null;
  if (!draft) {
    box.append(el("h3", {}, `Macro ${i + 1}`),
      el("div", { class: "remap-empty" },
        el("div", {}, "Este espacio está vacío"),
        el("small", { style: "color:var(--faint)" }, "Graba una secuencia de teclas o construye la macro paso a paso"),
        el("button", { class: "btn primary", style: "margin-top:10px", onclick: () => { draft = { name: `Macro ${i + 1}`, steps: [], mode: "once", repeat: 2 }; renderMacroEditor(); } }, "+ Crear macro")));
    return;
  }
  const name = el("input", { class: "field", value: draft.name, maxlength: 32, style: "flex:1" });
  name.addEventListener("input", () => { draft.name = name.value; markDirty(); });
  const modes = el("div", { class: "seg" });
  for (const [v, l] of [["once", "Una vez"], ["repeat", "Repetir"], ["toggle", "Bucle on/off"]]) {
    modes.append(el("button", { class: draft.mode === v ? "active" : "", onclick: () => { draft.mode = v; markDirty(); renderMacroEditor(); } }, l));
  }
  const rep = el("input", { type: "number", class: "field", min: 1, max: 999, value: draft.repeat, title: "Repeticiones" });
  rep.addEventListener("input", () => { draft.repeat = Math.max(1, Math.min(999, +rep.value || 1)); markDirty(); });
  const recBtn = el("button", { class: "btn rec" + (recording ? " on" : ""), onclick: () => (recording ? stopRecording() : startRecording()) }, recording ? "■ Detener" : "● Grabar");

  box.append(el("h3", {}, `Macro ${i + 1}`, el("span", { class: "badge muted", id: "dirty" }, "")),
    el("div", { class: "row" }, name, modes, draft.mode === "repeat" ? rep : ""),
    el("div", { class: "row", style: "margin-top:10px" }, recBtn,
      el("label", { class: "switch", style: "gap:6px;font-size:12.5px;color:var(--muted)" }, "Grabar pausas", Object.assign(el("input", { type: "checkbox", id: "recdelays" }), { checked: localPref("recdelays"), onchange: (e) => localPref("recdelays", e.target.checked) }), el("span", { class: "tg", style: "transform:scale(.8)" })),
      el("span", { class: "spacer" }),
      el("button", { class: "btn sm", onclick: () => { captureKey = true; renderMacroEditor(); } }, captureKey ? "Pulsa una tecla…" : "+ Tecla"),
      el("button", { class: "btn sm", onclick: () => addStep({ t: "text", s: "" }) }, "+ Texto"),
      el("button", { class: "btn sm", onclick: () => addStep({ t: "delay", ms: 100 }) }, "+ Pausa"),
      el("button", { class: "btn sm", onclick: () => addStep({ t: "click", b: "left" }) }, "+ Clic")));

  const list = el("div", { class: "steps" });
  if (!draft.steps.length) list.append(el("div", { class: "empty-steps" }, recording ? "Grabando… pulsa teclas en esta ventana" : "Sin pasos todavía. Pulsa ● Grabar y escribe la secuencia."));
  draft.steps.forEach((s, j) => list.append(stepRow(s, j)));
  box.append(list);

  const ks = macroKeys(i);
  const test = el("textarea", { class: "testarea", placeholder: "Área de prueba: al pulsar Probar, la macro escribirá aquí" });
  box.append(el("div", { class: "row" },
    el("button", { class: "btn primary", onclick: saveMacro }, "Guardar"),
    el("button", { class: "btn", onclick: async () => {
      if (!(await saveMacro())) return;
      const ta = $(".testarea"); ta.value = ""; ta.focus();
      send("/api/macro/test", { index: i, delay_ms: 500 });
    } }, "▶ Probar"),
    el("button", { class: "btn" + (pickMacro === i ? " primary" : ""), onclick: () => setPick(pickMacro === i ? null : i) }, pickMacro === i ? "Elige una tecla arriba…" : "Asignar a tecla"),
    el("span", { class: "spacer" }),
    el("button", { class: "btn danger", onclick: deleteMacro }, "Borrar")),
    el("p", { class: "note", style: "margin:10px 0 0" }, ks.length
      ? `Se activa con: ${ks.map((k) => k.label || "Espacio").join(", ")}. Funciona en cualquier aplicación mientras K552 Studio esté abierto o en la bandeja.`
      : pickMacro === i ? "" : "Asígnala a una tecla para usarla desde el teclado."),
    pickMacro === i ? el("p", { class: "note assign-hint", style: "margin:4px 0 0" }, "Haz clic en la tecla del teclado de arriba que lanzará esta macro") : "",
    test);
  if (S.hotkeysFailed?.includes(i)) box.append(el("p", { class: "note", style: "color:var(--warn)" }, `⚠ Otra aplicación ya usa F${13 + i}; esta macro no podrá dispararse.`));
}

function stepRow(s, j) {
  const ops = el("div", { class: "ops" },
    el("button", { title: "Subir", onclick: () => moveStep(j, -1) }, "↑"),
    el("button", { title: "Bajar", onclick: () => moveStep(j, 1) }, "↓"),
    el("button", { title: "Quitar", onclick: () => { draft.steps.splice(j, 1); markDirty(); renderMacroEditor(); } }, "×"));
  const body = el("div", { class: "body" });
  let ic = "⌨";
  if (["tap", "down", "up"].includes(s.t)) {
    const lab = { tap: "pulsar", down: "mantener", up: "soltar" }[s.t];
    body.append(el("span", { class: "kcap" }, codeLabel(s.code)),
      el("button", { class: "act", title: "Cambiar acción", onclick: () => { s.t = { tap: "down", down: "up", up: "tap" }[s.t]; markDirty(); renderMacroEditor(); } }, lab));
  } else if (s.t === "delay") {
    ic = "⏱";
    const n = el("input", { type: "number", class: "field", min: 1, max: 60000, value: s.ms });
    n.addEventListener("input", () => { s.ms = Math.max(1, Math.min(60000, +n.value || 1)); markDirty(); });
    body.append(n, el("span", { style: "color:var(--muted)" }, "ms"));
  } else if (s.t === "text") {
    ic = "T";
    const tx = el("input", { class: "field", value: s.s, placeholder: "Texto a escribir", style: "flex:1" });
    tx.addEventListener("input", () => { s.s = tx.value; markDirty(); });
    body.append(tx);
  } else if (s.t === "click") {
    ic = "🖱";
    const sel = el("select", { class: "select", style: "flex:0 1 160px;height:28px" });
    for (const [v, l] of [["left", "Clic izquierdo"], ["right", "Clic derecho"], ["middle", "Clic central"]]) sel.append(Object.assign(el("option", { value: v }, l), { selected: s.b === v }));
    sel.addEventListener("change", () => { s.b = sel.value; markDirty(); });
    body.append(sel);
  }
  return el("div", { class: "step" }, el("span", { class: "ic" }, ic), body, ops);
}
function moveStep(j, d) {
  const k = j + d;
  if (k < 0 || k >= draft.steps.length) return;
  [draft.steps[j], draft.steps[k]] = [draft.steps[k], draft.steps[j]];
  markDirty(); renderMacroEditor();
}
function addStep(s) { draft.steps.push(s); markDirty(); renderMacroEditor(); const l = $(".steps"); if (l) l.scrollTop = l.scrollHeight; }
function markDirty() { const d = $("#dirty"); if (d) d.textContent = "Sin guardar"; }
function localPref(k, v) { try { if (v === undefined) { const x = localStorage.getItem("k552." + k); return x == null ? true : x === "1"; } localStorage.setItem("k552." + k, v ? "1" : "0"); } catch { return true; } }

async function saveMacro() {
  if (!draft) return false;
  if (!draft.steps.length) { toast("La macro no tiene pasos"); return false; }
  const r = await send("/api/macros", { index: curMacro, macro: draft });
  if (!r) return false;
  S.macros[curMacro] = r.macro; S.hotkeysFailed = r.hotkeysFailed;
  draft = JSON.parse(JSON.stringify(r.macro));
  renderMacros(); toast("Macro guardada");
  return true;
}
async function deleteMacro() {
  if (S.macros[curMacro] && !confirm("¿Borrar esta macro? La tecla asignada volverá a su función original.")) return;
  const r = await send("/api/macros", { index: curMacro, macro: null });
  if (r) { S.macros[curMacro] = null; S.keymap = r.keymap; }
  draft = null; renderMacros(); renderRemapList(); renderTags();
}
function setPick(i) {
  pickMacro = i;
  $("#kb").classList.toggle("pick", i != null);
  if (view === "macros") renderMacroEditor();
}
async function assignMacroKey(k) {
  if (!S.macros[pickMacro]) { if (!(await saveMacro())) { setPick(null); return; } }
  const rec = [2, 2, MACRO_BASE + pickMacro];
  S.keymap[k.km] = rec;
  send("/api/keymap", { keymap: S.keymap });
  toast(`${k.label || "Espacio"} ahora lanza “${S.macros[pickMacro].name}”`);
  setPick(null); renderMacros(); renderRemapList(); renderTags();
}

function startRecording() {
  if (!draft) return;
  recording = true; recLast = 0;
  renderMacroEditor();
  document.activeElement?.blur();
}
function stopRecording() {
  if (!recording && !captureKey) return;
  recording = false; captureKey = false;
  if (draft) compactSteps(draft.steps);
  if (view === "macros") renderMacroEditor();
}
function onRecordKey(ev, up) {
  ev.preventDefault(); ev.stopPropagation();
  if (ev.repeat) return;
  if (!draft) return;
  if (captureKey) {
    if (up) return;
    captureKey = false; addStep({ t: "tap", code: ev.code });
    return;
  }
  const now = performance.now();
  if (recLast && localPref("recdelays")) {
    const ms = Math.round(now - recLast);
    if (ms >= 10) draft.steps.push({ t: "delay", ms });
  }
  recLast = now;
  draft.steps.push({ t: up ? "up" : "down", code: ev.code });
  markDirty();
  renderMacroEditor();
  const l = $(".steps"); if (l) l.scrollTop = l.scrollHeight;
}
// down + (pausa corta) + up de la misma tecla -> un solo paso "pulsar"
function compactSteps(steps) {
  for (let j = 0; j < steps.length; j++) {
    const a = steps[j], b = steps[j + 1], c = steps[j + 2];
    if (a?.t === "down" && b?.t === "up" && b.code === a.code) { steps.splice(j, 2, { t: "tap", code: a.code }); }
    else if (a?.t === "down" && b?.t === "delay" && b.ms < 150 && c?.t === "up" && c.code === a.code) { steps.splice(j, 3, { t: "tap", code: a.code }); }
  }
  if (steps[steps.length - 1]?.t === "delay") steps.pop();
  if (steps[0]?.t === "delay") steps.shift();
}
function renderMacros() { renderMacroList(); renderMacroEditor(); renderTags(); }

/* ---------------------------------------------------------------- Automático */
let apps = [];
async function loadApps() {
  try { apps = (await api("/api/apps")).apps; } catch { apps = []; }
  const sel = $("#newapp");
  sel.innerHTML = "";
  sel.append(el("option", { value: "" }, apps.length ? "Elige una aplicación abierta…" : "No hay aplicaciones con ventana"));
  for (const a of apps) if (!S.automation.rules.some((r) => r.exe === a)) sel.append(el("option", { value: a }, a));
  sel.append(el("option", { value: "__custom" }, "Escribir nombre del .exe…"));
}
$("#refreshapps").addEventListener("click", loadApps);
$("#newapp").addEventListener("change", (ev) => {
  const custom = $("#customexe");
  if (ev.target.value === "__custom" && !custom) {
    const inp = el("input", { class: "field", id: "customexe", placeholder: "ej. valorant.exe", style: "flex:1" });
    inp.addEventListener("keydown", (e) => { e.stopPropagation(); if (e.key === "Enter") $("#addrule").click(); });
    ev.target.after(inp); inp.focus();
  } else if (ev.target.value !== "__custom" && custom) custom.remove();
});
$("#addrule").addEventListener("click", () => {
  let exe = $("#newapp").value;
  if (exe === "__custom") exe = ($("#customexe")?.value || "").trim().toLowerCase();
  if (!exe) return toast("Elige una aplicación");
  $("#customexe")?.remove();
  if (!exe.endsWith(".exe")) exe += ".exe";
  if (S.automation.rules.some((r) => r.exe === exe)) return toast("Ya existe una regla para " + exe);
  S.automation.rules.push({ exe, scene: S.scenes.length ? 0 : -1, enabled: true });
  saveAuto(); loadApps();
  if (!S.scenes.length) toast("Crea una escena en Iluminación para asignarla");
});
function renderRules() {
  const box = $("#rules");
  box.innerHTML = "";
  if (!S.automation.rules.length) box.append(el("div", { class: "empty-steps" }, "Sin reglas. Ej.: al abrir tu juego, activa la escena “Juego”."));
  S.automation.rules.forEach((r, i) => {
    const sel = el("select", { class: "select" });
    sel.append(el("option", { value: -1 }, "— sin escena —"));
    S.scenes.forEach((s, j) => sel.append(Object.assign(el("option", { value: j }, s.name), { selected: r.scene === j })));
    sel.addEventListener("change", () => { r.scene = +sel.value; saveAuto(); });
    const tg = el("input", { type: "checkbox" }); tg.checked = r.enabled !== false;
    tg.addEventListener("change", () => { r.enabled = tg.checked; saveAuto(); });
    box.append(el("div", { class: "rule" + (S.runtime === r.exe ? " live" : "") },
      el("span", { class: "exe", title: r.exe }, r.exe), sel,
      el("label", { class: "switch" }, tg, el("span", { class: "tg", style: "transform:scale(.85)" })),
      el("button", { class: "btn sm danger", title: "Quitar", onclick: () => { S.automation.rules.splice(i, 1); saveAuto(); loadApps(); } }, "×")));
  });
}
const saveAuto = throttle(() => { send("/api/automation", S.automation); renderRules(); }, 150);
$("#idle").addEventListener("input", (ev) => { S.automation.idle_minutes = +ev.target.value; renderAuto(); saveAuto(); });
$("#background").addEventListener("change", (ev) => { S.automation.background = ev.target.checked; saveAuto(); });
$("#autostart").addEventListener("change", async (ev) => {
  const r = await send("/api/settings", { autostart: ev.target.checked });
  if (r) toast(ev.target.checked ? "K552 Studio se iniciará con Windows (en la bandeja)" : "Inicio con Windows desactivado");
  else ev.target.checked = !ev.target.checked;
});
function renderAuto() {
  const idle = $("#idle"); idle.value = S.automation.idle_minutes; rangeFill(idle);
  $("#v-idle").textContent = S.automation.idle_minutes ? `${S.automation.idle_minutes} min` : "Nunca";
  $("#background").checked = S.automation.background !== false;
  $("#autostart").checked = !!S.autostart;
  renderRules();
}

/* ---------------------------------------------------------------- Copia de seguridad */
$("#backup").addEventListener("click", async () => {
  const r = await fetch("/api/backup", { headers: { "X-Token": TOKEN } });
  const a = el("a", { href: URL.createObjectURL(await r.blob()), download: `k552studio-${new Date().toISOString().slice(0, 10)}.json` });
  document.body.append(a); a.click(); a.remove();
  toast("Copia de seguridad guardada");
});
$("#restorefile").addEventListener("change", async (ev) => {
  const f = ev.target.files[0]; ev.target.value = "";
  if (!f) return;
  let data;
  try { data = JSON.parse(await f.text()); } catch { return toast("El archivo no es una copia válida"); }
  if (!data.config) return toast("El archivo no es una copia de K552 Studio");
  if (!confirm("¿Reemplazar toda la configuración actual por la de la copia?")) return;
  const r = await send("/api/restore", { config: data.config });
  if (r) { Object.assign(S, r.state); renderAll(); toast("Configuración restaurada"); }
});

/* ---------------------------------------------------------------- cabecera */
function renderHeaderPills() {
  $("#gamepill").hidden = !S.winlock;
  const ap = $("#autopill");
  ap.hidden = !S.runtime;
  $("#autotext").textContent = S.runtime === "idle" ? "Luces en reposo" : `Auto: ${S.runtime}`;
  const mp = $("#macropill");
  mp.hidden = playingMacro == null;
  if (playingMacro != null) $("#macrotext").textContent = `⚡ ${S.macros[playingMacro]?.name || "Macro"}`;
}
function renderAll() {
  $("#numpad").checked = S.numpad; $("#winlock").checked = S.winlock;
  buildKeyboard(); renderLight(); renderSlots(); renderScenes(); renderRemapList(); selectKey(null);
  draft = null; renderMacros(); renderAuto(); renderHeaderPills(); renderDevice();
}

/* ---------------------------------------------------------------- inicio */
(async function init() {
  try { S = await api("/api/state"); }
  catch (e) { document.body.innerHTML = `<p style="padding:40px;color:#aaa">No se pudo conectar con K552 Studio (${e.message}). Ábrelo con el lanzador.</p>`; return; }
  renderEffects(); renderTools();
  brush = S.effect.color.slice(); renderBrush();
  renderAll();
  requestAnimationFrame(() => { moveInd(); layoutSize(); });
  new ResizeObserver(() => { layoutSize(); moveInd(); }).observe($("#kbwrap"));
  connectEvents();
  requestAnimationFrame(frame);
})();
