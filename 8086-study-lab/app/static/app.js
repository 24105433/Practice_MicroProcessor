/* 8086 Microprocessor & Interfacing Lab — vanilla JS front end. */
"use strict";

// ------------------------------------------------------------------ helpers
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const hx = (n, w = 2) => n.toString(16).toUpperCase().padStart(w, "0");
const asmHex = (n, w = 2) => { const s = hx(n, w); return (/^[A-F]/.test(s) ? "0" : "") + s + "h"; };
const bin = (n, w = 8) => n.toString(2).padStart(w, "0");

async function api(path, opts = {}) {
  const init = { headers: { "Content-Type": "application/json" }, ...opts };
  if (init.body && typeof init.body !== "string") init.body = JSON.stringify(init.body);
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `HTTP ${r.status}`);
  return data;
}
let toastTimer;
function toast(msg, ms = 2600) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), ms);
}
function fail(e) { console.error(e); toast("Error: " + e.message, 4000); }

// Minimal markdown: code fences, tables, lists, **bold**, `code`.
function md(src) {
  const lines = String(src).split("\n");
  let out = "", i = 0;
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith("```")) {
      const buf = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) buf.push(lines[i++]);
      i++;
      out += `<pre><code>${esc(buf.join("\n"))}</code></pre>`;
    } else if (l.trim().startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(lines[i++]);
      const cells = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      out += "<table><thead><tr>" + cells(rows[0]).map((c) => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>";
      rows.slice(2).forEach((r) => { out += "<tr>" + cells(r).map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>"; });
      out += "</tbody></table>";
    } else if (/^\s*(-|\d+\.)\s/.test(l)) {
      const ordered = /^\s*\d+\./.test(l);
      out += ordered ? "<ol>" : "<ul>";
      while (i < lines.length && /^\s*(-|\d+\.)\s/.test(lines[i])) out += `<li>${inline(lines[i++].replace(/^\s*(-|\d+\.)\s/, ""))}</li>`;
      out += ordered ? "</ol>" : "</ul>";
    } else if (!l.trim()) {
      i++;
    } else {
      const buf = [];
      while (i < lines.length && lines[i].trim() && !/^(```|\s*\||\s*(-|\d+\.)\s)/.test(lines[i])) buf.push(lines[i++]);
      out += `<p>${inline(buf.join(" "))}</p>`;
    }
  }
  return `<div class="md">${out}</div>`;
}

// ------------------------------------------------------------------ router
const views = {};
let currentView = "dashboard";
function show(view) {
  currentView = view;
  $$(".nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + view));
  const v = views[view];
  if (v && !v.ready) { v.ready = true; v.init(); } else if (v && v.refresh) v.refresh();
  $("#main").scrollTop = 0;
}
$$(".nav button").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
$("#reset-progress").addEventListener("click", async () => {
  if (!confirm("Delete all attempts, drafts and completed lessons?")) return;
  await api("/api/progress/reset", { method: "POST" });
  toast("Progress reset");
  views.asm.ready && views.asm.loadList();
  show("dashboard");
});

// ------------------------------------------------------------------ SVG schematic
const SV = {
  tag(x, y, text, cls = "") {
    const w = Math.max(44, 9 + text.length * 7.4);
    return { w, svg: `<path class="tag ${cls}" d="M${x} ${y - 9}H${x + w - 8}L${x + w} ${y}L${x + w - 8} ${y + 9}H${x}Z"/><text class="tag-t" x="${x + 5}" y="${y + 4}">${esc(text)}</text>` };
  },
  tagRight(xEnd, y, text, cls = "") { // tag whose pointed end is at xEnd
    const w = Math.max(44, 9 + text.length * 7.4);
    return SV.tag(xEnd - w, y, text, cls).svg;
  },
  wire: (d) => `<path class="wire" d="${d}"/>`,
  inverter(x, y) { // input at x, output at x+22
    return `<path class="gate" d="M${x} ${y - 7}L${x + 14} ${y}L${x} ${y + 7}Z"/><circle class="gate" cx="${x + 18}" cy="${y}" r="3.6"/>`;
  },
  gate(type, x, y, h, w = 54) { // top-left (x,y); returns shape + output point
    const base = type.replace(/^N/, "");
    let d;
    if (base === "AND") d = `M${x} ${y}H${x + w * 0.45}A${w * 0.55} ${h / 2} 0 0 1 ${x + w * 0.45} ${y + h}H${x}Z`;
    else d = `M${x} ${y}Q${x + w * 0.32} ${y + h / 2} ${x} ${y + h}Q${x + w * 0.7} ${y + h} ${x + w} ${y + h / 2}Q${x + w * 0.7} ${y} ${x} ${y}Z`;
    let svg = `<path class="gate" d="${d}"/>`;
    let ox = x + w;
    if (type.startsWith("N")) { svg += `<circle class="gate" cx="${x + w + 4}" cy="${y + h / 2}" r="4"/>`; ox += 8; }
    svg += `<text class="sub-t" x="${base === "OR" ? x + w * 0.36 : x + 8}" y="${y + h / 2 + 3}">${type}</text>`;
    return { svg, ox, oy: y + h / 2, inX: base === "OR" ? x + 7 : x };
  },
  gateInputs(n, y, h) { return Array.from({ length: n }, (_, k) => y + (k + 0.5) * h / n); },
};

function gateHeight(n) { return Math.max(36, n * 19); }

// draw one input line: tag -> [inverter] -> (tx, ty)
function inputLine(signal, inverted, ty, tx, tagX = 8) {
  const t = SV.tag(tagX, ty, signal, signal === "M/IO#" || signal === "BHE#" ? "power" : "");
  let s = t.svg;
  const start = tagX + t.w;
  if (inverted) {
    const ix = Math.max(start + 10, tx - 52);
    s += SV.wire(`M${start} ${ty}H${ix}`) + SV.inverter(ix, ty) + SV.wire(`M${ix + 22} ${ty}H${tx}`);
  } else s += SV.wire(`M${start} ${ty}H${tx}`);
  return s;
}

function chipBox(dev, x, y) {
  const regPins = dev.rs.slice().reverse(); // A1 then A0
  const pins = [["CS#", 24], ["RD#", 64], ["WR#", 84]];
  regPins.forEach((p, k) => pins.push([p.chip, 108 + k * 20]));
  const h = 108 + regPins.length * 20 + 14;
  const w = 128;
  let s = `<rect class="body" x="${x}" y="${y}" width="${w}" height="${h}" rx="3"/>`;
  s += `<text class="title-t" x="${x + w / 2}" y="${y - 8}" text-anchor="middle">${esc(dev.label)} · ${esc(dev.title)}</text>`;
  pins.forEach(([name, dy]) => { s += `<text class="pin-t" x="${x + 6}" y="${y + dy + 4}">${name}</text>`; });
  // RD#/WR# and RS stubs with net tags
  [["RD#", 64], ["WR#", 84]].forEach(([n, dy]) => { s += SV.wire(`M${x - 18} ${y + dy}H${x}`) + SV.tagRight(x - 18, y + dy, n, "power"); });
  regPins.forEach((p, k) => { const yy = y + 108 + k * 20; s += SV.wire(`M${x - 18} ${yy}H${x}`) + SV.tagRight(x - 18, yy, p.cpu); });
  const dy = y + h / 2;
  s += `<text class="pin-t" x="${x + w - 6}" y="${dy + 4}" text-anchor="end">D7-D0</text>`;
  s += SV.wire(`M${x + w} ${dy}H${x + w + 18}`) + SV.tag(x + w + 18, dy, dev.data).svg;
  s += `<text class="sub-t" x="${x + w + 18}" y="${dy + 24}">${dev.data === "D15-D8" ? "odd bank" : ""}</text>`;
  return { svg: s, h, w, csY: y + 24 };
}

function renderSchematic(sch) {
  let s = "", W = 0, H = 0;
  if (sch.method === "gates") {
    const g = sch.gate, n = g.inputs.length, gh = Math.max(40, n * 21);
    const gx = 300, gy = 36;
    const G = SV.gate(g.type, gx, gy, gh, 60);
    s += `<text class="title-t" x="${gx}" y="${gy - 12}">${g.type} address decoder</text>`;
    SV.gateInputs(n, gy, gh).forEach((yy, k) => { s += inputLine(g.inputs[k].signal, g.inputs[k].inverted, yy, G.inX); });
    s += G.svg;
    const cx = 520, dev = sch.devices[0];
    const C = chipBox(dev, cx, 40);
    s += SV.wire(`M${G.ox} ${G.oy}H${G.ox + 30}V${C.csY}H${cx}`) + `<text class="sub-t" x="${G.ox + 4}" y="${G.oy - 6}">CS#</text>`;
    s += C.svg;
    W = cx + C.w + 110; H = Math.max(gy + gh, 40 + C.h) + 30;
  } else {
    const dec = sch.decoder, DX = 360, DW = 112;
    const order = [["A", dec.A], ["B", dec.B], ["C", dec.C], ["G1", dec.G1], ["G2A#", dec.G2A], ["G2B#", dec.G2B]];
    let cursor = 40;
    const pinY = [];
    order.forEach(([pin, net]) => {
      const need = typeof net === "string" || net.kind !== "gate" ? 30 : gateHeight(net.gate.inputs.length) + 16;
      pinY.push(cursor + need / 2);
      cursor += need;
    });
    const top = 22, bottom = cursor + 8;
    s += `<rect class="body" x="${DX}" y="${top}" width="${DW}" height="${bottom - top}" rx="3"/>`;
    s += `<text class="title-t" x="${DX + DW / 2}" y="${top - 8}" text-anchor="middle">74LS138</text>`;
    order.forEach(([pin, net], k) => {
      const y = pinY[k];
      s += `<text class="pin-t" x="${DX + 6}" y="${y + 4}">${pin}</text>`;
      if (typeof net === "string") { s += inputLine(net, false, y, DX); return; }
      if (net.kind === "line") s += inputLine(net.signal, false, y, DX);
      else if (net.kind === "vcc" || net.kind === "gnd") s += SV.wire(`M${DX - 40} ${y}H${DX}`) + SV.tagRight(DX - 40, y, net.signal, "power");
      else {
        const ins = net.gate.inputs, gh = gateHeight(ins.length), gx = 230, gy = y - gh / 2;
        const G = SV.gate(net.gate.type, gx, gy, gh);
        SV.gateInputs(ins.length, gy, gh).forEach((yy, j) => { s += inputLine(ins[j].signal, ins[j].inverted, yy, G.inX); });
        s += G.svg + SV.wire(`M${G.ox} ${G.oy}H${DX}`);
      }
    });
    // outputs
    const ySpan = (bottom - top - 30) / 7;
    const yOut = (k) => top + 15 + k * ySpan;
    const used = new Map();
    sch.devices.forEach((d, i) => used.set(Number(d.cs.source.replace(/\D/g, "")), (used.get(Number(d.cs.source.replace(/\D/g, ""))) || []).concat(i)));
    for (let k = 0; k < 8; k++) {
      const y = yOut(k);
      s += `<text class="pin-t" x="${DX + DW - 6}" y="${y + 4}" text-anchor="end">Y${k}#</text>`;
      s += used.has(k) ? SV.wire(`M${DX + DW} ${y}H${DX + DW + 12}`) : `<path class="nc" d="M${DX + DW} ${y}h8"/>`;
    }
    // chips
    const CX = 760;
    let cy = 40, routeIdx = 0;
    sch.devices.forEach((dev, i) => {
      const C = chipBox(dev, CX, cy);
      const k = Number(dev.cs.source.replace(/\D/g, ""));
      const ys = yOut(k), xr = DX + DW + 22 + routeIdx * 12;
      routeIdx++;
      if (dev.cs.gate) {
        const ins = dev.cs.gate.inputs, gh = gateHeight(ins.length), gx = 640, gy = C.csY - gh / 2;
        const G = SV.gate(dev.cs.gate.type, gx, gy, gh, 50);
        const iy = SV.gateInputs(ins.length, gy, gh);
        s += SV.wire(`M${DX + DW + 12} ${ys}H${xr}V${iy[0]}H${G.inX}`);
        for (let j = 1; j < ins.length; j++) {
          const sig = ins[j];
          const t = SV.tag(530, iy[j], sig.signal, sig.signal === "BHE#" ? "power" : "");
          s += t.svg;
          if (sig.inverted) s += SV.wire(`M${530 + t.w} ${iy[j]}H${G.inX - 30}`) + SV.inverter(G.inX - 30, iy[j]) + SV.wire(`M${G.inX - 8} ${iy[j]}H${G.inX}`);
          else s += SV.wire(`M${530 + t.w} ${iy[j]}H${G.inX}`);
        }
        s += G.svg + SV.wire(`M${G.ox} ${G.oy}H${CX}`);
      } else {
        s += SV.wire(`M${DX + DW + 12} ${ys}H${xr}V${C.csY}H${CX}`);
      }
      s += C.svg;
      cy += C.h + 46;
    });
    W = CX + 128 + 110; H = Math.max(bottom, cy - 20) + 20;
  }
  return `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Chip-select schematic">${s}</svg>`;
}

// ------------------------------------------------------------------ DASHBOARD
views.dashboard = {
  init() { this.render(); },
  refresh() { this.render(); },
  async render() {
    const el = $("#view-dashboard");
    let d;
    try { d = await api("/api/dashboard"); } catch (e) { return fail(e); }
    const acc = d.totals.attempts ? Math.round(100 * d.totals.correct / d.totals.attempts) + "%" : "—";
    const chipNames = { "8255": "8255 PPI", "8253": "8253 PIT", "8259": "8259 PIC", decoding: "Address decoding" };
    el.innerHTML = `
      <div class="view-head"><div><h1>Dashboard</h1><p>Your progress across the interfacing course.</p></div>
        <button class="btn primary" id="weak-btn">Drill My Weak Spots</button></div>
      <div class="grid g4">
        <div class="card stat"><span class="num">${d.lessons_done}/${d.lessons_total}</span><span class="lab">Lessons completed</span></div>
        <div class="card stat"><span class="num">${d.boss_done}/${d.boss_total}</span><span class="lab">Boss challenges cleared</span></div>
        <div class="card stat"><span class="num">${d.totals.attempts}</span><span class="lab">Graded attempts</span></div>
        <div class="card stat"><span class="num">${acc}</span><span class="lab">Overall accuracy</span></div>
      </div>
      <div class="grid g2" style="margin-top:14px">
        <div class="card"><h3>Programming tracks</h3>
          ${d.tracks.map((t) => `<div class="bar-row"><span class="lab">${t.track}. ${esc(t.title)}</span><span class="val">${t.done}/${t.total}</span>
            <div class="bar ok"><span style="width:${100 * t.done / t.total}%"></span></div></div>`).join("")}
        </div>
        <div>
          <div class="card"><h3>Accuracy by chip</h3>
            ${Object.entries(d.chips).map(([k, v]) => `<div class="bar-row"><span class="lab">${chipNames[k]}</span>
              <span class="val">${v.accuracy == null ? "no data" : v.accuracy + "% · " + v.attempts}</span>
              <div class="bar"><span style="width:${v.accuracy || 0}%"></span></div></div>`).join("")}
          </div>
          <div class="card"><h3>Weak spots</h3>
            ${d.weak_spots.length ? `<table><tbody>${d.weak_spots.map((w) => `<tr><td>${esc(w.label)}</td><td class="mono">${w.accuracy}%</td><td class="muted small">${w.attempts} tries</td></tr>`).join("")}</tbody></table>`
              : `<p class="muted">No weak spots yet. Topics show up here once your accuracy on them drops below 90% (2+ attempts).</p>`}
          </div>
        </div>
      </div>
      <div class="card" style="margin-top:14px"><h3>Recent mistakes</h3>
        ${d.recent_mistakes.length ? d.recent_mistakes.map((m) => `<div class="mistake"><div>${esc(m.label)} <span class="pill">${esc(m.module)}</span></div>
          <div class="muted small">${esc((m.detail && (m.detail.message || m.detail.name || m.detail.title)) || "")}</div>
          <div class="meta">${new Date(m.ts).toLocaleString()}</div></div>`).join("")
          : `<p class="muted">Nothing yet. Every wrong answer is logged here with what went wrong.</p>`}
      </div>`;
    $("#weak-btn").addEventListener("click", startWeakSpot);
  },
};

async function startWeakSpot() {
  try {
    const w = await api("/api/weakspots/next");
    toast(w.reason, 4000);
    if (w.type === "drill") { show("words"); views.words.tab("drill"); views.words.drill.load(w.drill); }
    else { views.decoder.problem = w.problem; show("decoder"); views.decoder.setProblem(w.problem); }
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ ADDRESS LAB
views.decoder = {
  problem: null, bits: [],
  init() {
    $("#view-decoder").innerHTML = `
      <div class="view-head"><div><h1>Address &amp; Chip-Select Lab</h1><p>Read the schematic, fill the 16-bit address map, then the register addresses.</p></div></div>
      <div class="card row">
        <label class="field">Difficulty<select id="dc-diff"><option value="beginner">Beginner · 8-bit I/O</option><option value="intermediate">Intermediate · 16-bit + 74LS138</option><option value="exam">Exam · banks + don't-care</option></select></label>
        <label class="field">Chip<select id="dc-chip"><option value="">Any</option><option>8255</option><option>8253</option><option>8259</option></select></label>
        <label class="field">Bus<select id="dc-bus"><option value="">Auto</option><option value="8bit">8-bit bus</option><option value="even">8086 even bank</option><option value="odd">8086 odd bank</option></select></label>
        <label class="field">Decoder<select id="dc-method"><option value="">Auto</option><option value="138">74LS138</option><option value="gates">Logic gates</option></select></label>
        <span class="spacer"></span><button class="btn primary" id="dc-new">New problem</button>
      </div>
      <div class="card"><div class="row"><h2 id="dc-title">Schematic</h2><span class="spacer"></span><span class="pill" id="dc-meta"></span></div>
        <div class="schematic-wrap" id="dc-svg"></div>
        <p class="muted small" style="margin:8px 0 0">Tags such as <code>A5</code> are CPU address lines; a triangle with a bubble is an inverter. <code>M/IO#</code> = 0 during I/O cycles.</p>
      </div>
      <div class="card"><div class="row"><h2>16-bit address map</h2><span class="spacer"></span>
          <div class="legend"><span class="l1">1 fixed</span><span class="l0">0 fixed</span><span class="lrs">RS register select</span><span class="lx">X don't care</span></div></div>
        <p class="muted small" style="margin:2px 0 6px">Click a cell (or focus it and type 1 / 0 / X / R) to cycle 1 &rarr; 0 &rarr; X &rarr; RS.</p>
        <div class="addr-grid" id="dc-heads"></div><div class="addr-grid" id="dc-grid"></div>
        <h2 style="margin-top:16px">Register addresses <span class="muted small">(take X = 0)</span></h2>
        <div class="reg-inputs" id="dc-regs"></div>
        <div class="row" style="margin-top:14px"><button class="btn primary" id="dc-check">Check</button>
          <button class="btn" id="dc-explain">Explain how to solve</button><button class="btn ghost" id="dc-clear">Clear</button></div>
        <div id="dc-feedback"></div>
      </div>
      <div class="card hidden" id="dc-explain-card"></div>`;
    $("#dc-heads").innerHTML = Array.from({ length: 16 }, (_, i) => `<div class="addr-head">A${15 - i}</div>`).join("");
    $("#dc-new").addEventListener("click", () => this.newProblem());
    $("#dc-check").addEventListener("click", () => this.check());
    $("#dc-explain").addEventListener("click", () => this.explain());
    $("#dc-clear").addEventListener("click", () => this.resetInputs());
    $("#dc-grid").addEventListener("click", (e) => { const b = e.target.closest(".addr-bit"); if (b) this.cycle(+b.dataset.i); });
    $("#dc-grid").addEventListener("keydown", (e) => {
      const b = e.target.closest(".addr-bit"); if (!b) return;
      const map = { "1": "1", "0": "0", x: "X", X: "X", r: "RS", R: "RS" };
      const i = +b.dataset.i;
      if (map[e.key]) { this.setBit(i, map[e.key]); const nb = $(`.addr-bit[data-i="${i + 1}"]`); nb && nb.focus(); e.preventDefault(); }
      else if (e.key === "ArrowRight") { const nb = $(`.addr-bit[data-i="${i + 1}"]`); nb && nb.focus(); }
      else if (e.key === "ArrowLeft") { const nb = $(`.addr-bit[data-i="${i - 1}"]`); nb && nb.focus(); }
    });
    if (!this.problem) this.newProblem(); else this.setProblem(this.problem);
  },
  async newProblem() {
    const q = new URLSearchParams({ difficulty: $("#dc-diff").value });
    [["chip", "#dc-chip"], ["bus", "#dc-bus"], ["method", "#dc-method"]].forEach(([k, s]) => { if ($(s).value) q.set(k, $(s).value); });
    try { this.setProblem(await api("/api/decoder/problem?" + q)); } catch (e) { fail(e); }
  },
  setProblem(p) {
    if (!$("#dc-grid")) { this.problem = p; return; }
    this.problem = p;
    const dev = p.devices[0];
    $("#dc-diff").value = p.params.difficulty;
    $("#dc-title").textContent = `${dev.title} — ${p.method === "138" ? "74LS138 decoder" : "gate decoder"}`;
    $("#dc-meta").textContent = `${dev.bus_label} · seed ${p.params.seed}`;
    $("#dc-svg").innerHTML = renderSchematic(p.schematic);
    $("#dc-regs").innerHTML = dev.registers.map((r) => `<label class="field">${esc(r.name)}<input type="text" class="mono" data-id="${r.id}" placeholder="e.g. 0080h" autocomplete="off"></label>`).join("");
    this.resetInputs();
  },
  resetInputs() {
    this.bits = Array(16).fill("");
    this.drawGrid();
    $$("#dc-regs input").forEach((i) => { i.value = ""; i.classList.remove("wrong", "right"); });
    $("#dc-feedback").innerHTML = "";
    $("#dc-explain-card").classList.add("hidden");
  },
  drawGrid(marks = {}) {
    $("#dc-grid").innerHTML = this.bits.map((v, i) => `<button class="addr-bit ${marks[i] || ""}" data-i="${i}" data-v="${v}" aria-label="A${15 - i} = ${v || "blank"}">${v || "·"}</button>`).join("");
  },
  cycle(i) {
    const order = ["1", "0", "X", "RS"];
    this.setBit(i, order[(order.indexOf(this.bits[i]) + 1) % order.length]);
  },
  setBit(i, v) {
    this.bits[i] = v;
    const b = $(`.addr-bit[data-i="${i}"]`);
    b.dataset.v = v; b.textContent = v; b.classList.remove("wrong", "right");
    b.setAttribute("aria-label", `A${15 - i} = ${v}`);
  },
  async check() {
    const addresses = {};
    $$("#dc-regs input").forEach((i) => { addresses[i.dataset.id] = i.value; });
    try {
      const r = await api("/api/decoder/grade", { method: "POST", body: { params: this.problem.params, bits: this.bits, addresses } });
      const wrongLines = new Set(r.bits.wrong.map((w) => w.line));
      this.drawGrid(Object.fromEntries(this.bits.map((_, i) => [i, wrongLines.has(`A${15 - i}`) ? "wrong" : "right"])));
      const wrongIds = new Set(r.addresses.wrong.map((w) => w.id));
      $$("#dc-regs input").forEach((i) => { i.classList.toggle("wrong", wrongIds.has(i.dataset.id)); i.classList.toggle("right", !wrongIds.has(i.dataset.id)); });
      const msgs = [...r.bits.wrong, ...r.addresses.wrong].map((w) => `<li>${esc(w.message)}</li>`).join("");
      $("#dc-feedback").innerHTML = r.correct
        ? `<div class="feedback ok"><b>Correct!</b> Address map and every register address match the circuit.</div>`
        : `<div class="feedback bad"><b>${r.bits.wrong.length} bit(s) and ${r.addresses.wrong.length} address(es) wrong.</b><ul>${msgs}</ul></div>`;
    } catch (e) { fail(e); }
  },
  async explain() {
    try {
      const sol = await api("/api/decoder/solution", { method: "POST", body: this.problem.params });
      const dev = sol.devices[0];
      const card = $("#dc-explain-card");
      card.classList.remove("hidden");
      card.innerHTML = `<h2>How to solve it</h2><ol class="steps">${dev.steps.map((s) => `<li>${esc(s.replace(/^\d+\.\s*/, ""))}</li>`).join("")}</ol>
        <h3 style="margin-top:14px">Answer</h3>
        <table class="answer-table"><thead><tr><th>Line</th><th>Value</th><th>Why</th></tr></thead><tbody>
        ${dev.table.map((t) => `<tr><td class="mono">${t.line}</td><td class="mono k${t.kind === "1" ? "1" : t.kind}">${t.kind}</td><td class="small">${esc(t.reason)}</td></tr>`).join("")}
        </tbody></table>
        <table style="margin-top:12px"><thead><tr><th>Register</th><th>RS</th><th>Primary address</th><th>Last alias</th></tr></thead><tbody>
        ${dev.registers.map((r) => `<tr><td>${esc(r.name)}</td><td class="mono">${r.rs}</td><td class="mono">${r.hex}</td><td class="mono muted">${r.alias_last_hex}</td></tr>`).join("")}
        </tbody></table>
        <p class="muted small">Step between registers: +${dev.step}. Aliases: ${dev.alias_count} copies (${esc(dev.alias_range)}).</p>`;
      card.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) { fail(e); }
  },
};

// ------------------------------------------------------------------ COMMAND BYTE LAB
const WORD_GROUPS = [
  ["8255", [["8255_mode", "Mode Set"], ["8255_bsr", "BSR"]]],
  ["8253", [["8253_cw", "Control Word"]]],
  ["8259", [["8259_icw1", "ICW1"], ["8259_icw2", "ICW2"], ["8259_icw3m", "ICW3 M"], ["8259_icw3s", "ICW3 S"], ["8259_icw4", "ICW4"], ["8259_ocw1", "OCW1"], ["8259_ocw2", "OCW2"]]],
];
let WORDS = null;
async function loadWords() { if (!WORDS) WORDS = Object.fromEntries((await api("/api/words")).map((w) => [w.kind, w])); return WORDS; }
function fieldRaw(v, f) { return (v >> f.lo) & ((1 << (f.hi - f.lo + 1)) - 1); }
function fieldMeaning(v, f) {
  const raw = fieldRaw(v, f);
  if (f.fixed !== null && f.fixed !== undefined) return raw === f.fixed ? { ok: true, label: f.options[0].label } : { ok: false, label: `INVALID — must be ${bin(f.fixed, f.hi - f.lo + 1)}` };
  if (f.invalid[raw]) return { ok: false, label: "INVALID — " + f.invalid[raw] };
  const canon = f.aliases[raw] ?? raw;
  const o = f.options.find((x) => x.value === canon);
  return { ok: true, label: o ? o.label : bin(raw, f.hi - f.lo + 1), canon };
}
function bandsHtml(word) {
  // one label per bit column, spanning field widths via repeated cells
  let cells = "";
  word.fields.forEach((f, k) => {
    const width = f.hi - f.lo + 1;
    cells += `<div class="band ${k % 2 ? "alt" : ""}" style="grid-column: span ${width}">${esc(f.label)}</div>`;
  });
  return `<div class="field-bands">${cells}</div>`;
}

views.words = {
  init() {
    $("#view-words").innerHTML = `
      <div class="view-head"><div><h1>Command Byte Lab</h1><p>Flip D7..D0 to see what each bit means, or drill encode/decode against the clock.</p></div></div>
      <div class="tabs"><button data-tab="sandbox" class="active">Sandbox</button><button data-tab="drill">Drill</button></div>
      <div id="wl-sandbox"></div><div id="wl-drill" class="hidden"></div>`;
    $$("#view-words .tabs button").forEach((b) => b.addEventListener("click", () => this.tab(b.dataset.tab)));
    this.sandbox.init();
    this.drill.init();
  },
  tab(t) {
    $$("#view-words .tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === t));
    $("#wl-sandbox").classList.toggle("hidden", t !== "sandbox");
    $("#wl-drill").classList.toggle("hidden", t !== "drill");
  },
  sandbox: {
    kind: "8255_mode", value: 0x80,
    async init() {
      await loadWords();
      $("#wl-sandbox").innerHTML = `
        <div class="card">
          <div class="word-picker" id="sb-picker">${WORD_GROUPS.map(([chip, ks]) => `<span class="grp">${chip}</span>` + ks.map(([k, l]) => `<button data-kind="${k}">${l}</button>`).join("")).join("")}</div>
          <div class="row"><h2 id="sb-name"></h2><span class="pill" id="sb-target"></span><span class="spacer"></span>
            <label class="row small muted">Type a value <input type="text" id="sb-hex" class="mono" style="width:80px" placeholder="9Bh"></label></div>
          <div class="bits" id="sb-bits"></div><div id="sb-bands"></div>
          <div class="readout"><span class="big" id="sb-hexout"></span><span class="bin" id="sb-binout"></span><span class="muted small" id="sb-note"></span></div>
          <table class="field-table"><thead><tr><th style="width:80px">Bits</th><th>Field</th><th style="width:60px">Value</th><th style="width:300px">Setting</th></tr></thead><tbody id="sb-fields"></tbody></table>
          <h3 style="margin-top:14px">Assembly</h3><pre id="sb-asm"></pre>
        </div>
        <div class="grid g2" style="margin-top:14px">
          <div class="card"><h2>8253 count calculator</h2>
            <div class="row">
              <label class="field">CLK (Hz)<input type="number" id="pc-clk" value="2000000" style="width:130px"></label>
              <label class="field">Find N from<select id="pc-by"><option value="f">Output frequency</option><option value="d">Delay</option></select></label>
              <label class="field"><span id="pc-vlab">f_out (Hz)</span><input type="number" id="pc-val" value="1000" step="any" style="width:120px"></label>
            </div>
            <div class="row" style="margin-top:8px">
              <label class="field">Counter<select id="pc-cnt"><option value="0">Counter 0</option><option value="1">Counter 1</option><option value="2">Counter 2</option></select></label>
              <label class="field">Mode<select id="pc-mode">${[0, 1, 2, 3, 4, 5].map((m) => `<option value="${m}" ${m === 3 ? "selected" : ""}>Mode ${m}</option>`).join("")}</select></label>
              <label class="field">Format<select id="pc-bcd"><option value="0">Binary</option><option value="1">BCD</option></select></label>
              <label class="field">Base port<input type="text" id="pc-port" value="40h" class="mono" style="width:80px"></label>
              <label class="field">Bus step<select id="pc-step"><option value="1">+1 (8-bit)</option><option value="2">+2 (8086 bank)</option></select></label>
            </div>
            <div class="row" style="margin-top:10px"><button class="btn primary" id="pc-go">Calculate</button></div>
            <div id="pc-out"></div>
          </div>
          <div class="card"><h2>8259 ICW sequence visualizer</h2>
            <div class="row">
              <label class="field">Trigger<select id="ps-ltim"><option value="0">Edge</option><option value="1">Level</option></select></label>
              <label class="field">Config<select id="ps-role"><option value="single">Single</option><option value="master">Cascade master</option><option value="slave">Cascade slave</option></select></label>
              <label class="field">Base type<select id="ps-base">${Array.from({ length: 32 }, (_, i) => `<option value="${i * 8}" ${i === 1 ? "selected" : ""}>${hx(i * 8)}h</option>`).join("")}</select></label>
              <label class="field">EOI<select id="ps-aeoi"><option value="0">Normal</option><option value="1">Auto (AEOI)</option></select></label>
              <label class="field">Buffer<select id="ps-buf"><option value="0">Non-buffered</option><option value="2">Buffered slave</option><option value="3">Buffered master</option></select></label>
            </div>
            <div class="row" style="margin-top:8px">
              <label class="field">Command port (A0=0)<input type="text" id="ps-cmd" class="mono" value="20h" style="width:90px"></label>
              <label class="field">Data port (A0=1)<input type="text" id="ps-data" class="mono" value="21h" style="width:90px"></label>
              <label class="field" id="ps-sid-wrap">Slave ID<select id="ps-sid">${[0, 1, 2, 3, 4, 5, 6, 7].map((i) => `<option ${i === 2 ? "selected" : ""}>${i}</option>`).join("")}</select></label>
            </div>
            <div style="margin-top:8px" id="ps-slaves-wrap"><div class="small muted">Slaves on master IR lines</div><div class="check-grid" id="ps-slaves">${[7, 6, 5, 4, 3, 2, 1, 0].map((i) => `<label><input type="checkbox" value="${i}" ${i === 2 ? "checked" : ""}>IR${i}</label>`).join("")}</div></div>
            <div style="margin-top:8px"><div class="small muted">Enabled IR lines (OCW1)</div><div class="check-grid" id="ps-en">${[7, 6, 5, 4, 3, 2, 1, 0].map((i) => `<label><input type="checkbox" value="${i}" ${i === 0 ? "checked" : ""}>IR${i}</label>`).join("")}</div></div>
            <div id="ps-out" style="margin-top:12px"></div>
          </div>
        </div>`;
      $("#sb-picker").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) this.setKind(b.dataset.kind); });
      $("#sb-bits").addEventListener("click", (e) => { const b = e.target.closest(".bit"); if (b) this.toggle(+b.dataset.bit); });
      $("#sb-hex").addEventListener("change", (e) => {
        const t = e.target.value.trim().replace(/h$/i, "").replace(/^0x/i, "");
        const v = parseInt(t, 16);
        if (Number.isNaN(v) || v < 0 || v > 255) return toast("Enter a byte 00h-FFh");
        this.value = v;
        if (this.kind.startsWith("8255")) this.kind = v & 0x80 ? "8255_mode" : "8255_bsr";
        this.render();
      });
      $("#sb-fields").addEventListener("change", (e) => {
        const s = e.target.closest("select"); if (!s) return;
        const f = WORDS[this.kind].fields.find((x) => x.key === s.dataset.key);
        const mask = ((1 << (f.hi - f.lo + 1)) - 1) << f.lo;
        this.value = (this.value & ~mask) | (Number(s.value) << f.lo);
        this.render();
      });
      $("#pc-by").addEventListener("change", () => { $("#pc-vlab").textContent = $("#pc-by").value === "f" ? "f_out (Hz)" : "Delay (s)"; });
      $("#pc-go").addEventListener("click", () => this.calc());
      ["#ps-ltim", "#ps-role", "#ps-base", "#ps-aeoi", "#ps-buf", "#ps-cmd", "#ps-data", "#ps-sid"].forEach((s) => $(s).addEventListener("change", () => this.pic()));
      $("#ps-slaves").addEventListener("change", () => this.pic());
      $("#ps-en").addEventListener("change", () => this.pic());
      this.setKind(this.kind);
      this.calc();
      this.pic();
    },
    setKind(kind) {
      this.kind = kind;
      const w = WORDS[kind];
      // keep fixed bits valid when switching
      w.fields.forEach((f) => { if (f.fixed !== null && f.fixed !== undefined) { const m = ((1 << (f.hi - f.lo + 1)) - 1) << f.lo; this.value = (this.value & ~m) | (f.fixed << f.lo); } });
      if (kind === "8253_cw" && (this.value >> 6) === 3) this.value &= 0x3F;
      this.render();
    },
    toggle(bit) {
      this.value ^= 1 << bit;
      if (bit === 7 && this.kind.startsWith("8255")) this.kind = this.value & 0x80 ? "8255_mode" : "8255_bsr";
      this.render();
    },
    render() {
      const w = WORDS[this.kind], v = this.value;
      $$("#sb-picker button").forEach((b) => b.classList.toggle("active", b.dataset.kind === this.kind));
      $("#sb-name").textContent = w.name;
      $("#sb-target").textContent = "→ " + w.target;
      const fixedBits = new Set();
      w.fields.forEach((f) => { if (f.fixed !== null && f.fixed !== undefined) for (let b = f.lo; b <= f.hi; b++) fixedBits.add(b); });
      $("#sb-bits").innerHTML = [7, 6, 5, 4, 3, 2, 1, 0].map((b) => `<button class="bit ${(v >> b) & 1 ? "on" : ""} ${fixedBits.has(b) ? "fixed" : ""}" data-bit="${b}" aria-label="D${b} = ${(v >> b) & 1}">
        <span class="bn">D${b}</span><span class="sw"></span><span class="bv">${(v >> b) & 1}</span></button>`).join("");
      $("#sb-bands").innerHTML = bandsHtml(w);
      $("#sb-hexout").textContent = hx(v) + "h";
      $("#sb-binout").textContent = bin(v).replace(/(\d{4})(\d{4})/, "$1 $2") + "b";
      $("#sb-note").textContent = w.note;
      let valid = true;
      $("#sb-fields").innerHTML = w.fields.map((f) => {
        const m = fieldMeaning(v, f);
        valid = valid && m.ok;
        const bits = f.hi === f.lo ? `D${f.hi}` : `D${f.hi}-D${f.lo}`;
        const raw = bin(fieldRaw(v, f), f.hi - f.lo + 1);
        const setting = f.fixed !== null && f.fixed !== undefined || !m.ok
          ? `<span class="${m.ok ? "muted" : "invalid"}">${esc(m.label)}</span>`
          : `<select data-key="${f.key}">${f.options.map((o) => `<option value="${o.value}" ${o.value === m.canon ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
        return `<tr><td class="mono">${bits}</td><td>${esc(f.label)}</td><td class="mono">${raw}</td><td>${setting}</td></tr>`;
      }).join("");
      const port = { "8255": "CTRL", "8253": "CTRL", "8259": w.target.includes("A0=0") ? "PIC_CMD" : "PIC_DATA" }[w.chip];
      $("#sb-asm").textContent = valid ? `MOV AL, ${asmHex(v)}     ; ${w.name}\nOUT ${port}, AL       ; ${w.target}\n; (use MOV DX, port / OUT DX, AL if the port is above 0FFh)`
        : "; invalid for this word: fix the red field(s)";
    },
    async calc() {
      const by = $("#pc-by").value, val = Number($("#pc-val").value), clk = Number($("#pc-clk").value);
      const bcd = $("#pc-bcd").value === "1";
      try {
        const r = await api("/api/pit/count", { method: "POST", body: { f_clk: clk, f_out: by === "f" ? val : null, delay_s: by === "d" ? val : null, bcd } });
        let html = `<ol class="steps" style="margin-top:12px">${r.steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>`;
        if (r.fits) {
          const cnt = Number($("#pc-cnt").value), mode = Number($("#pc-mode").value);
          const cw = (cnt << 6) | (r.rl << 4) | (mode << 1) | (bcd ? 1 : 0);
          let base = 0x40;
          try { base = parseInt($("#pc-port").value.replace(/h$/i, ""), 16); } catch (_) { /* keep default */ }
          const step = Number($("#pc-step").value);
          const cport = base + cnt * step, ctrl = base + 3 * step;
          const big = ctrl > 0xff;
          const out = (p, comment) => big ? `MOV DX, ${asmHex(p, 4)}\nOUT DX, AL       ; ${comment}` : `OUT ${asmHex(p)}, AL      ; ${comment}`;
          let code = `MOV AL, ${asmHex(cw)}       ; C${cnt}, ${r.rl === 1 ? "LSB only" : "LSB then MSB"}, mode ${mode}, ${bcd ? "BCD" : "binary"}\n${out(ctrl, "control word")}\n`;
          code += `MOV AL, ${asmHex(r.lsb)}\n${out(cport, "count LSB")}\n`;
          if (r.rl === 3) code += `MOV AL, ${asmHex(r.msb)}\n${out(cport, "count MSB (after the LSB)")}\n`;
          html += `<div class="row"><span class="pill">N = ${r.n}</span><span class="pill">load ${r.load_hex}</span><span class="pill">${esc(r.rl_label)}</span><span class="pill">control word ${hx(cw)}h</span></div><pre style="margin-top:8px">${esc(code)}</pre>`;
        }
        $("#pc-out").innerHTML = html;
      } catch (e) { $("#pc-out").innerHTML = `<div class="feedback bad">${esc(e.message)}</div>`; }
    },
    async pic() {
      const role = $("#ps-role").value;
      $("#ps-slaves-wrap").classList.toggle("hidden", role !== "master");
      $("#ps-sid-wrap").classList.toggle("hidden", role !== "slave");
      const checked = (s) => $$(s + " input:checked").map((i) => Number(i.value));
      const body = {
        level: $("#ps-ltim").value === "1", single: role === "single", base_type: Number($("#ps-base").value),
        slave_irs: role === "master" ? checked("#ps-slaves") : [], slave_id: role === "slave" ? Number($("#ps-sid").value) : null,
        aeoi: $("#ps-aeoi").value === "1", buf: Number($("#ps-buf").value), enabled_irs: checked("#ps-en"),
        cmd_port: $("#ps-cmd").value, data_port: $("#ps-data").value,
      };
      try {
        const r = await api("/api/pic/sequence", { method: "POST", body });
        const portName = (s) => s.port == null ? (s.a0 ? "PIC_DATA" : "PIC_CMD") : (s.port > 0xff ? "DX" : asmHex(s.port));
        let code = "";
        r.sequence.forEach((s) => {
          code += `MOV AL, ${asmHex(s.value)}     ; ${s.name}\n`;
          if (s.port != null && s.port > 0xff) code += `MOV DX, ${asmHex(s.port, 4)}\n`;
          code += `OUT ${portName(s)}, AL\n`;
        });
        const en = body.enabled_irs.sort();
        const cmdTxt = $("#ps-cmd").value;
        code += `; ISR epilogue: ${body.aeoi ? "AEOI set — no EOI needed" : `MOV AL, 20h / OUT ${cmdTxt}, AL (non-specific EOI)`} then IRET`;
        $("#ps-out").innerHTML = `<ol class="seq">${r.sequence.map((s) => `<li><span><b>${esc(s.name)}</b><br><span class="a0">A0 = ${s.a0}${s.port != null ? " · port " + hx(s.port, s.port > 0xff ? 4 : 2) + "h" : ""}</span></span>
            <span class="val">${s.hex}</span><span class="small muted">${esc(s.explain)}</span></li>`).join("")}</ol>
          <pre style="margin-top:10px">${esc(code)}</pre>
          ${en.length ? `<table style="margin-top:8px"><thead><tr><th>IR</th><th>Type</th><th>IVT address</th><th>IP at</th><th>CS at</th></tr></thead><tbody>
          ${en.map((i) => r.ivt[i]).map((v, k) => `<tr><td>IR${en[k]}</td><td class="mono">${v.type_hex}</td><td class="mono">${v.address_hex}</td><td class="mono">${v.ip_at}</td><td class="mono">${v.cs_at}</td></tr>`).join("")}</tbody></table>` : ""}`;
      } catch (e) { $("#ps-out").innerHTML = `<div class="feedback bad">${esc(e.message)}</div>`; }
    },
  },
  drill: {
    cur: null, answered: false, score: { ok: 0, n: 0, streak: 0 }, timer: null, left: 0,
    init() {
      $("#wl-drill").innerHTML = `
        <div class="card row">
          <label class="field">Chip<select id="dr-chip"><option value="">Mixed</option><option>8255</option><option>8253</option><option>8259</option></select></label>
          <label class="field">Mode<select id="dr-mode"><option value="">Mixed</option><option value="encode">Encode (spec → hex)</option><option value="decode">Decode (hex → spec)</option></select></label>
          <label class="field">Timer<select id="dr-timed"><option value="0">Untimed</option><option value="45">45 s / question</option><option value="25">25 s / question</option></select></label>
          <span class="spacer"></span>
          <div class="scorebar"><span>Score <b id="dr-score">0/0</b></span><span>Streak <b id="dr-streak">0</b></span><span class="timer" id="dr-timer"></span></div>
          <button class="btn primary" id="dr-new">New question</button>
        </div>
        <div class="card drill-card" id="dr-card"><p class="muted">Press <b>New question</b> to start. <kbd>Enter</kbd> submits, and <kbd>Enter</kbd> again goes to the next one.</p></div>`;
      $("#dr-new").addEventListener("click", () => this.next());
      $("#dr-card").addEventListener("keydown", (e) => {
        if (e.key !== "Enter") return;
        e.preventDefault();
        this.answered ? this.next() : this.submit();
      });
    },
    async next() {
      const q = new URLSearchParams();
      if ($("#dr-chip").value) q.set("chip", $("#dr-chip").value);
      if ($("#dr-mode").value) q.set("mode", $("#dr-mode").value);
      try { this.load(await api("/api/drill?" + q)); } catch (e) { fail(e); }
    },
    load(d) {
      this.cur = d; this.answered = false;
      const card = $("#dr-card");
      const head = `<div class="row"><span class="pill">${esc(d.chip)}</span><span class="pill">${d.mode === "encode" ? "Encode" : "Decode"}</span><span class="pill">${esc(d.name)}</span><span class="muted small">written to ${esc(d.target)}</span></div>`;
      if (d.mode === "encode") {
        card.innerHTML = `${head}<p class="drill-prompt">Write the <b>${esc(d.name)}</b> for:</p>
          <ul class="drill-spec">${d.spec.map((s) => `<li><b>${esc(s.bits)} · ${esc(s.field)}</b>${esc(s.meaning)}</li>`).join("")}</ul>
          <div class="row"><input type="text" class="hexbox" id="dr-ans" placeholder="??h" autocomplete="off" maxlength="5">
            <span class="mono muted" id="dr-preview">-------- b</span><button class="btn primary" id="dr-submit">Submit</button></div>
          <div id="dr-fb"></div>`;
        const inp = $("#dr-ans");
        inp.addEventListener("input", () => {
          const v = parseInt(inp.value.replace(/h$/i, ""), 16);
          $("#dr-preview").textContent = Number.isNaN(v) || v > 255 ? "-------- b" : bin(v).replace(/(\d{4})(\d{4})/, "$1 $2") + " b";
        });
        inp.focus();
      } else {
        const fields = d.word.fields.filter((f) => f.fixed === null || f.fixed === undefined);
        card.innerHTML = `${head}<p class="drill-prompt">Decode <span class="mono" style="color:var(--accent);font-size:22px;font-weight:700">${d.hex}</span>
            <span class="mono muted">= ${bin(d.value).replace(/(\d{4})(\d{4})/, "$1 $2")}b</span> as a ${esc(d.name)}.</p>
          <table class="field-table"><tbody>${fields.map((f) => `<tr><td class="mono" style="width:80px">${f.hi === f.lo ? "D" + f.hi : `D${f.hi}-D${f.lo}`}</td><td>${esc(f.label)}</td>
            <td style="width:320px"><select data-key="${f.key}"><option value="">— choose —</option>${f.options.map((o) => `<option value="${o.value}">${esc(o.label)}</option>`).join("")}</select></td></tr>`).join("")}</tbody></table>
          <div class="row" style="margin-top:10px"><button class="btn primary" id="dr-submit">Submit</button></div><div id="dr-fb"></div>`;
        const first = $("#dr-card select"); first && first.focus();
      }
      $("#dr-submit").addEventListener("click", () => this.submit());
      this.startTimer();
    },
    startTimer() {
      clearInterval(this.timer);
      const secs = Number($("#dr-timed").value);
      const t = $("#dr-timer");
      if (!secs) { t.textContent = ""; return; }
      this.left = secs;
      const tick = () => {
        t.textContent = this.left + "s";
        t.classList.toggle("low", this.left <= 5);
        if (this.left-- <= 0) { clearInterval(this.timer); if (!this.answered) { toast("Time's up"); this.submit(true); } }
      };
      tick();
      this.timer = setInterval(tick, 1000);
    },
    async submit(timeout = false) {
      if (this.answered || !this.cur) return;
      const d = this.cur;
      let answer;
      if (d.mode === "encode") answer = $("#dr-ans").value.trim() || (timeout ? "--" : "");
      else { answer = {}; $$("#dr-card select").forEach((s) => { if (s.value !== "") answer[s.dataset.key] = Number(s.value); }); }
      if (d.mode === "encode" && !answer) return toast("Type a hex value first");
      clearInterval(this.timer);
      this.answered = true;
      try {
        const r = await api("/api/drill/grade", { method: "POST", body: { kind: d.kind, mode: d.mode, value: d.value, answer } });
        this.score.n++;
        if (r.correct) { this.score.ok++; this.score.streak++; } else this.score.streak = 0;
        $("#dr-score").textContent = `${this.score.ok}/${this.score.n}`;
        $("#dr-streak").textContent = this.score.streak;
        let html = `<div class="feedback ${r.correct ? "ok" : "bad"}"><b>${r.correct ? "Correct!" : esc(r.message)}</b>`;
        if (!r.correct && d.mode === "encode" && r.given_bin) {
          const wrong = new Set(r.diff.wrong_bits);
          const row = (label, bits) => `<span class="rl">${label}</span>` + [...bits].map((c, i) => `<span class="c ${wrong.has(7 - i) ? "bad" : ""}">${c}</span>`).join("");
          html += `<div class="diff-bits"><span></span>${[7, 6, 5, 4, 3, 2, 1, 0].map((b) => `<span class="h">D${b}</span>`).join("")}
            ${row("yours", r.given_bin)}${row("correct", r.expected_bin)}</div>
            <ul>${r.diff.fields.map((f) => `<li>${esc(f.message)}</li>`).join("")}</ul>`;
        }
        if (!r.correct && d.mode === "decode") {
          html += `<ul>${r.wrong.map((w) => `<li>${esc(w.message)} <span class="muted">(you chose ${esc(w.given)})</span></li>`).join("")}</ul>`;
          r.wrong.forEach((w) => { const s = $(`#dr-card select[data-key="${w.key}"]`); s && s.classList.add("wrong"); });
        }
        html += `<table style="margin-top:10px"><thead><tr><th>Bits</th><th>Field</th><th>Value</th><th>Meaning</th></tr></thead><tbody>
          ${r.explain.map((x) => `<tr><td class="mono">${x.bits}</td><td>${esc(x.field)}</td><td class="mono">${x.raw}</td><td>${esc(x.meaning)}</td></tr>`).join("")}</tbody></table>
          <div class="row" style="margin-top:10px"><button class="btn primary" id="dr-next">Next question ⏎</button></div></div>`;
        $("#dr-fb").innerHTML = html;
        $("#dr-next").addEventListener("click", () => this.next());
        $("#dr-next").focus();
      } catch (e) { this.answered = false; fail(e); }
    },
  },
};

// ------------------------------------------------------------------ PROGRAMMING TRACK
const CHEATSHEET = `
<h3>Port I/O</h3>
<pre><code>OUT 80h, AL        ; port &lt;= 0FFh: direct
MOV DX, 0F06h      ; port  &gt; 0FFh: through DX
OUT DX, AL
IN  AL, DX</code></pre>
<h3>8255 (A1A0: 00 PA · 01 PB · 10 PC · 11 CTRL)</h3>
<table><tr><th>D7</th><th>D6-5</th><th>D4</th><th>D3</th><th>D2</th><th>D1</th><th>D0</th></tr>
<tr><td>1</td><td>GA mode</td><td>PA</td><td>PC7-4</td><td>GB mode</td><td>PB</td><td>PC3-0</td></tr></table>
<p class="small muted">1 = input. <code>80h</code> all out · <code>9Bh</code> all in · BSR: <code>0 000 bbb s</code> (<code>09h</code> set PC4)</p>
<h3>8253 (00 C0 · 01 C1 · 10 C2 · 11 CTRL)</h3>
<table><tr><th>D7-6</th><th>D5-4</th><th>D3-1</th><th>D0</th></tr><tr><td>SC</td><td>RL 01 LSB · 10 MSB · 11 both</td><td>Mode 0-5</td><td>BCD</td></tr></table>
<p class="small muted">N = f_clk / f_out. Write LSB first, then MSB. <code>36h</code> C0 mode 3 · <code>B6h</code> C2 mode 3</p>
<h3>8259 (A0 = 0 command · A0 = 1 data)</h3>
<table><tr><th>Word</th><th>A0</th><th>Typical</th></tr>
<tr><td>ICW1</td><td>0</td><td><code>13h</code> single · <code>11h</code> cascade</td></tr>
<tr><td>ICW2</td><td>1</td><td>base type (multiple of 8)</td></tr>
<tr><td>ICW3</td><td>1</td><td>cascade only: master mask / slave ID</td></tr>
<tr><td>ICW4</td><td>1</td><td><code>01h</code> 8086, normal EOI</td></tr>
<tr><td>OCW1</td><td>1</td><td>mask, 1 = disabled</td></tr>
<tr><td>OCW2</td><td>0</td><td><code>20h</code> non-specific EOI</td></tr></table>
<p class="small muted">IVT address = (base + n) × 4 → IP there, CS at +2.</p>
<h3>ISR skeleton</h3>
<pre><code>isr:  PUSH AX
      ; ... work ...
      MOV AL, 20h
      OUT PIC_CMD, AL   ; EOI
      POP AX
      IRET</code></pre>
<h3>Flags &amp; jumps</h3>
<p class="small">Unsigned: <code>JA JAE JB JBE</code> · Signed: <code>JG JGE JL JLE</code> · <code>JE/JZ JNE/JNZ JC JNC</code> · <code>LOOP</code> uses CX.</p>
<p class="small">Shifts by more than 1 need the count in <code>CL</code> on the 8086. <code>MUL</code>/<code>DIV</code> take no immediate; clear <code>DX</code> before a 16-bit <code>DIV</code>.</p>`;

function attachEditor(textarea, gutter, onChange) {
  const sync = () => {
    const n = textarea.value.split("\n").length;
    gutter.textContent = Array.from({ length: n }, (_, i) => i + 1).join("\n");
    gutter.scrollTop = textarea.scrollTop;
  };
  textarea.addEventListener("input", () => { sync(); onChange && onChange(); });
  textarea.addEventListener("scroll", () => { gutter.scrollTop = textarea.scrollTop; });
  textarea.addEventListener("keydown", (e) => {
    if (e.key === "Tab") {
      e.preventDefault();
      const s = textarea.selectionStart, en = textarea.selectionEnd, v = textarea.value;
      if (e.shiftKey) {
        const ls = v.lastIndexOf("\n", s - 1) + 1;
        const m = v.slice(ls).match(/^ {1,4}|^\t/);
        if (m) { textarea.value = v.slice(0, ls) + v.slice(ls + m[0].length); textarea.selectionStart = textarea.selectionEnd = Math.max(ls, s - m[0].length); }
      } else {
        textarea.value = v.slice(0, s) + "    " + v.slice(en);
        textarea.selectionStart = textarea.selectionEnd = s + 4;
      }
      sync(); onChange && onChange();
    }
  });
  return sync;
}

function renderCheck(r) {
  let html = `<div class="feedback ${r.passed ? "ok" : "bad"}"><b>${r.passed ? "All checks passed — lesson complete!" : "Not yet. Fix the red items:"}</b>
    <ul class="checklist" style="margin-top:8px">${r.items.map((i) => `<li class="${i.ok ? "ok" : "bad"}">${esc(i.message)}</li>`).join("")}</ul></div>`;
  if (r.run) {
    const regs = ["AX", "BX", "CX", "DX", "SI", "DI", "SP", "BP"].map((k) => `<span>${k}=${r.run.regs[k] || "?"}</span>`).join("");
    html += `<details class="run-info" style="margin-top:10px" ${r.passed ? "" : "open"}><summary>Simulator run: ${esc(r.run.halted)} after ${r.run.steps} steps</summary>
      <div class="regs">${regs}</div>
      <div>Flags: ${Object.entries(r.run.flags || {}).filter(([k]) => ["CF", "ZF", "SF", "OF"].includes(k)).map(([k, v]) => `${k}=${v}`).join(" ")}</div>
      <div>OUT log: ${r.run.outs.length ? r.run.outs.slice(0, 24).map(esc).join(", ") + (r.run.outs.length > 24 ? " …" : "") : "(none)"}</div>
      ${r.run.console ? `<div>Console: "${esc(r.run.console)}"</div>` : ""}</details>`;
  }
  return html;
}

views.asm = {
  list: null, cur: null, hintShown: 0, saveTimer: null,
  init() {
    $("#view-asm").innerHTML = `
      <div class="view-head"><div><h1>8086 Programming Track</h1><p>30 lessons, emu8086 / MASM syntax. Your code runs on a built-in 8086 checker.</p></div>
        <button class="btn" id="as-cheat">Cheat sheet</button></div>
      <div class="asm-layout">
        <div class="card lesson-list" id="as-list"></div>
        <div class="card lesson-brief" id="as-brief"></div>
        <div class="asm-editor-col">
          <div class="card">
            <div class="row" style="margin-bottom:8px"><b id="as-file" class="mono small"></b><span class="spacer"></span>
              <button class="btn sm ghost" id="as-reset">Reset to starter</button>
              <button class="btn sm" id="as-sol">Reveal solution</button>
              <button class="btn sm" id="as-export">Export .asm</button></div>
            <div class="editor"><div class="gutter" id="as-gutter"></div><textarea id="as-code" spellcheck="false" autocapitalize="off" autocomplete="off" aria-label="Assembly editor"></textarea></div>
            <div class="row" style="margin-top:10px"><button class="btn primary" id="as-check">Check my code</button><span class="muted small">Ctrl+Enter · Tab indents · drafts auto-save</span></div>
            <div class="solution-box hidden" id="as-solbox"></div>
            <div id="as-result"></div>
          </div>
        </div>
      </div>
      <aside class="drawer" id="cheat-drawer" aria-label="Cheat sheet"><h2>Cheat sheet <button class="btn sm" id="cheat-close">Close</button></h2>${CHEATSHEET}</aside>`;
    const ta = $("#as-code");
    this.sync = attachEditor(ta, $("#as-gutter"), () => this.autosave());
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); this.check(); } });
    $("#as-list").addEventListener("click", (e) => { const b = e.target.closest("button[data-id]"); if (b) this.open(b.dataset.id); });
    $("#as-check").addEventListener("click", () => this.check());
    $("#as-sol").addEventListener("click", () => this.toggleSolution());
    $("#as-export").addEventListener("click", () => this.exportAsm());
    $("#as-reset").addEventListener("click", () => { if (confirm("Replace your code with the starter template?")) { ta.value = this.cur.starter; this.sync(); this.autosave(); } });
    $("#as-cheat").addEventListener("click", () => $("#cheat-drawer").classList.add("open"));
    $("#cheat-close").addEventListener("click", () => $("#cheat-drawer").classList.remove("open"));
    this.loadList(true);
  },
  async loadList(openFirst = false) {
    try { this.list = await api("/api/lessons"); } catch (e) { return fail(e); }
    let html = "", lastTrack = 0;
    this.list.lessons.forEach((l) => {
      if (l.track !== lastTrack) { html += `<div class="trk">${l.track}. ${esc(l.track_title)}</div>`; lastTrack = l.track; }
      html += `<button data-id="${l.id}" class="${l.completed ? "done" : ""} ${this.cur && this.cur.id === l.id ? "active" : ""}"><span class="ck">${l.completed ? "✓" : "○"}</span><span>${esc(l.title)}</span></button>`;
    });
    $("#as-list").innerHTML = html;
    if (openFirst) {
      const next = this.list.lessons.find((l) => !l.completed) || this.list.lessons[0];
      this.open(next.id);
    }
  },
  async open(id) {
    try { this.cur = await api("/api/lessons/" + id); } catch (e) { return fail(e); }
    const l = this.cur;
    this.hintShown = 0;
    $$("#as-list button").forEach((b) => b.classList.toggle("active", b.dataset.id === id));
    $("#as-brief").innerHTML = `<div class="muted small">Track ${l.track} · ${esc(l.track_title)}</div><h2>${esc(l.title)} ${l.completed ? '<span class="pill ok">done</span>' : ""}</h2>
      ${md(l.concept)}<div class="task"><b>Task.</b> ${esc(l.task)}</div>
      <div class="row"><button class="btn sm" id="as-hint">Show hint (0/${l.hints.length})</button></div><div id="as-hints"></div>`;
    $("#as-hint").addEventListener("click", () => this.hint());
    $("#as-file").textContent = `exports/${l.id}.asm`;
    $("#as-code").value = l.draft ?? l.starter;
    this.sync();
    $("#as-result").innerHTML = "";
    $("#as-solbox").classList.add("hidden");
    $("#as-sol").textContent = "Reveal solution";
  },
  hint() {
    const l = this.cur;
    if (this.hintShown >= l.hints.length) return;
    this.hintShown++;
    $("#as-hints").innerHTML = l.hints.slice(0, this.hintShown).map((h, i) => `<div class="hint"><b>Hint ${i + 1}.</b> ${md(h).replace(/^<div class="md"><p>|<\/p><\/div>$/g, "")}</div>`).join("");
    $("#as-hint").textContent = `Show hint (${this.hintShown}/${l.hints.length})`;
    $("#as-hint").disabled = this.hintShown >= l.hints.length;
  },
  autosave() {
    clearTimeout(this.saveTimer);
    const id = this.cur && this.cur.id, code = $("#as-code").value;
    this.saveTimer = setTimeout(() => { if (id) api(`/api/lessons/${id}/draft`, { method: "PUT", body: { code } }).catch(() => {}); }, 700);
  },
  async check() {
    const id = this.cur.id;
    $("#as-check").disabled = true;
    try {
      const r = await api(`/api/lessons/${id}/check`, { method: "POST", body: { code: $("#as-code").value } });
      $("#as-result").innerHTML = renderCheck(r);
      if (r.passed) { toast("Lesson complete ✓"); this.loadList(); }
    } catch (e) { fail(e); } finally { $("#as-check").disabled = false; }
  },
  async toggleSolution() {
    const box = $("#as-solbox");
    if (!box.classList.contains("hidden")) { box.classList.add("hidden"); $("#as-sol").textContent = "Reveal solution"; return; }
    try {
      const { solution } = await api(`/api/lessons/${this.cur.id}/solution`);
      box.innerHTML = `<div class="row" style="margin-top:12px"><h3 style="margin:0">Reference solution</h3><span class="spacer"></span><button class="btn sm" id="as-copy">Copy into editor</button></div><pre>${esc(solution)}</pre>`;
      $("#as-copy").addEventListener("click", () => { if (confirm("Replace your code with the solution?")) { $("#as-code").value = solution; this.sync(); this.autosave(); } });
      box.classList.remove("hidden");
      $("#as-sol").textContent = "Hide solution";
    } catch (e) { fail(e); }
  },
  async exportAsm() {
    try {
      const r = await api(`/api/lessons/${this.cur.id}/export`, { method: "POST", body: { code: $("#as-code").value } });
      toast("Saved " + r.path, 4500);
    } catch (e) { fail(e); }
  },
};

// ------------------------------------------------------------------ BOSS CHALLENGES
views.boss = {
  data: null, cur: null, stage: 1, locked: {},
  init() { this.renderList(); },
  refresh() { if (!this.cur) this.renderList(); },
  async renderList() {
    this.cur = null;
    try { this.data = await api("/api/boss"); } catch (e) { return fail(e); }
    $("#view-boss").innerHTML = `
      <div class="view-head"><div><h1>Interfacing Boss Challenges</h1><p>Exam simulator: decode the addresses, compute every control word, then write the code. Each stage locks in before the next opens.</p></div></div>
      <div class="boss-list">${this.data.challenges.map((c, i) => {
        const p = this.data.progress[c.id] || [];
        return `<button class="card boss-card" data-id="${c.id}"><div class="muted small">Boss ${i + 1} · ${c.chips.join(" + ")}</div>
          <h2 style="margin:4px 0 0">${esc(c.title)}</h2><div class="pips">${[1, 2, 3].map((s) => `<span class="${p.includes(s) ? "on" : ""}"></span>`).join("")}</div></button>`;
      }).join("")}</div>`;
    $$("#view-boss .boss-card").forEach((b) => b.addEventListener("click", () => this.open(b.dataset.id)));
  },
  async open(id) {
    try { this.cur = await api("/api/boss/" + id); } catch (e) { return fail(e); }
    const c = this.cur;
    this.locked = {};
    if (c.progress.length) {
      const sol = await api(`/api/boss/${id}/solution`);
      if (c.progress.includes(1)) this.locked[1] = sol.addresses;
      if (c.progress.includes(2)) this.locked[2] = sol.words;
    }
    this.stage = [1, 2, 3].find((s) => !c.progress.includes(s)) || 3;
    $("#view-boss").innerHTML = `
      <div class="view-head"><div><button class="btn sm ghost" id="bs-back">← All challenges</button><h1 style="margin-top:8px">${esc(c.title)}</h1></div></div>
      <div class="card"><p style="margin:0">${esc(c.scenario)}</p></div>
      <div class="card"><div class="schematic-wrap">${renderSchematic(c.schematic)}</div></div>
      <div class="stepper" id="bs-stepper"></div>
      <div class="card" id="bs-stage"></div>`;
    $("#bs-back").addEventListener("click", () => this.renderList());
    this.renderStage();
  },
  renderStepper() {
    const p = this.cur.progress;
    const names = ["Decode addresses", "Compute control words", "Write assembly"];
    $("#bs-stepper").innerHTML = names.map((n, i) => {
      const s = i + 1, done = p.includes(s) || this.locked[s];
      return `<div class="st ${done ? "done" : ""} ${this.stage === s ? "cur" : ""}"><b>Step ${s}${done ? " ✓" : ""}</b>${n}</div>`;
    }).join("");
  },
  renderStage() {
    this.renderStepper();
    const c = this.cur, el = $("#bs-stage");
    const nav = `<div class="row" style="margin-top:12px">${[1, 2, 3].map((s) => `<button class="btn sm ${s === this.stage ? "" : "ghost"}" data-go="${s}" ${this.canOpen(s) ? "" : "disabled"}>Step ${s}</button>`).join("")}<span class="spacer"></span><button class="btn sm ghost" id="bs-reveal">Reveal this step's answer</button></div>`;
    if (this.stage === 1) {
      const lk = this.locked[1];
      el.innerHTML = `<h2>Step 1 · Decode the register addresses</h2><p class="muted small">Every don't-care bit = 0. Hex with an h suffix, e.g. <code>0090h</code>.</p>
        ${c.devices.map((d) => `<h3 style="margin-top:12px">${esc(d.label)} · ${esc(d.title)} <span class="muted">(${esc(d.bus_label)})</span></h3>
          <div class="reg-inputs">${d.registers.map((r) => `<label class="field">${esc(r.name)}<input type="text" data-id="${r.id}" value="${lk ? lk[r.id] : ""}" ${lk ? "disabled class='right'" : ""} autocomplete="off"></label>`).join("")}</div>`).join("")}
        <div class="row" style="margin-top:12px"><button class="btn primary" id="bs-check" ${lk ? "disabled" : ""}>Check &amp; lock in</button></div><div id="bs-fb"></div>${nav}`;
    } else if (this.stage === 2) {
      const lk = this.locked[2];
      el.innerHTML = `<h2>Step 2 · Compute the control words</h2><p class="muted small">Locked addresses: <span class="locked-vals">${this.lockedAddrText()}</span></p>
        ${c.words.map((w) => `<div class="word-row"><span>${esc(w.label)}</span><input type="text" data-key="${w.key}" value="${lk ? lk[w.key] : ""}" ${lk ? "disabled class='right'" : ""} placeholder="hex" autocomplete="off"></div>`).join("")}
        <div class="row" style="margin-top:12px"><button class="btn primary" id="bs-check" ${lk ? "disabled" : ""}>Check &amp; lock in</button></div><div id="bs-fb"></div>${nav}`;
    } else {
      const lw = this.locked[2] || {};
      el.innerHTML = `<h2>Step 3 · Write the assembly</h2><p>${esc(c.task)}</p>
        <p class="muted small">Locked values — addresses: <span class="locked-vals">${this.lockedAddrText()}</span><br>words: <span class="locked-vals">${Object.entries(lw).map(([k, v]) => `${k}=${v}`).join(" · ")}</span></p>
        <div class="editor"><div class="gutter" id="bs-gutter"></div><textarea id="bs-code" spellcheck="false" aria-label="Assembly editor"></textarea></div>
        <div class="row" style="margin-top:10px"><button class="btn primary" id="bs-check">Check my code</button><span class="muted small">Ctrl+Enter</span></div><div id="bs-fb"></div>${nav}`;
      const ta = $("#bs-code");
      const key = "boss-draft-" + c.id;
      let draft = null;
      try { draft = localStorage.getItem(key); } catch (_) { /* storage unavailable */ }
      ta.value = draft || c.starter;
      const sync = attachEditor(ta, $("#bs-gutter"), () => { try { localStorage.setItem(key, ta.value); } catch (_) { /* ignore */ } });
      sync();
      ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); this.check(); } });
    }
    const chk = $("#bs-check");
    chk && chk.addEventListener("click", () => this.check());
    $$("#bs-stage [data-go]").forEach((b) => b.addEventListener("click", () => { this.stage = Number(b.dataset.go); this.renderStage(); }));
    $("#bs-reveal").addEventListener("click", () => this.reveal());
  },
  canOpen(s) { return s === 1 || !!this.locked[s - 1] || this.cur.progress.includes(s - 1); },
  lockedAddrText() {
    const lk = this.locked[1];
    if (!lk) return "(not yet)";
    return this.cur.devices.map((d) => `${d.label}: ` + d.registers.map((r) => lk[r.id]).join(", ")).join(" · ");
  },
  async check() {
    const c = this.cur, s = this.stage;
    let answers = {};
    if (s === 1) $$("#bs-stage input[data-id]").forEach((i) => { answers[i.dataset.id] = i.value; });
    if (s === 2) $$("#bs-stage input[data-key]").forEach((i) => { answers[i.dataset.key] = i.value; });
    if (s === 3) answers = { code: $("#bs-code").value };
    try {
      const r = await api(`/api/boss/${c.id}/grade`, { method: "POST", body: { stage: s, answers } });
      if (s === 3) {
        $("#bs-fb").innerHTML = renderCheck(r);
        if (r.correct) { c.progress = [...new Set([...c.progress, 3])]; this.renderStepper(); toast("Boss cleared! ★"); }
        return;
      }
      if (s === 1) {
        const wrong = new Set(r.wrong.map((w) => w.id));
        $$("#bs-stage input[data-id]").forEach((i) => { i.classList.toggle("wrong", wrong.has(i.dataset.id)); i.classList.toggle("right", !wrong.has(i.dataset.id)); });
        $("#bs-fb").innerHTML = r.correct ? `<div class="feedback ok"><b>Addresses verified and locked.</b></div>`
          : `<div class="feedback bad"><b>${r.wrong.length} address(es) wrong.</b><ul>${r.wrong.map((w) => `<li>${esc(w.device)} ${esc(w.name)}: you wrote ${esc(w.given)}.${esc(w.message.split(".").slice(1).join("."))}</li>`).join("")}</ul></div>`;
      } else {
        const wrong = new Set(r.wrong.map((w) => w.key));
        $$("#bs-stage input[data-key]").forEach((i) => { i.classList.toggle("wrong", wrong.has(i.dataset.key)); i.classList.toggle("right", !wrong.has(i.dataset.key)); });
        $("#bs-fb").innerHTML = r.correct ? `<div class="feedback ok"><b>Every word verified and locked.</b></div>`
          : `<div class="feedback bad"><b>${r.wrong.length} value(s) wrong.</b><ul>${r.wrong.map((w) => `<li><b>${esc(w.label)}</b> (you wrote ${esc(w.given)}): ${w.diff ? w.diff.fields.map((f) => esc(f.message)).join(" ") : "Hint: " + esc(w.why)}</li>`).join("")}</ul></div>`;
      }
      if (r.correct) {
        this.locked[s] = r.locked;
        c.progress = [...new Set([...c.progress, s])];
        setTimeout(() => { this.stage = s + 1; this.renderStage(); }, 700);
      }
    } catch (e) { fail(e); }
  },
  async reveal() {
    if (!confirm("Show the answer for this step? (It won't count as solved.)")) return;
    try {
      const sol = await api(`/api/boss/${this.cur.id}/solution`);
      let html;
      if (this.stage === 1) html = `<table><tbody>${this.cur.devices.map((d) => d.registers.map((r) => `<tr><td>${esc(d.label)} ${esc(r.name)}</td><td class="mono">${sol.addresses[r.id]}</td></tr>`).join("")).join("")}</tbody></table>`;
      else if (this.stage === 2) html = `<table><tbody>${this.cur.words.map((w) => `<tr><td>${esc(w.label)}</td><td class="mono">${sol.words[w.key]}</td></tr>`).join("")}</tbody></table>`;
      else html = `<pre>${esc(sol.code)}</pre>`;
      $("#bs-fb").innerHTML = `<div class="feedback"><b>Answer</b>${html}</div>`;
    } catch (e) { fail(e); }
  },
};

// ------------------------------------------------------------------ boot
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { const d = $("#cheat-drawer"); d && d.classList.remove("open"); } });
show("dashboard");
