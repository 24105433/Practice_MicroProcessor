/* =====================================================================
   8086 Live Hardware & Interfacing Studio — Main Vanilla JS Controller
   ===================================================================== */

(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  // Application state
  const state = {
    sim: null,
    prevRegs: {},
    activePitCounter: 0,
    presets: [],
    decPresets: [],
    decCircuit: null,
    decAddr: 0x0300,
    decBhe: 1,
    decMio: 0,
    quizPuzzle: null,
    quizBits: Array(16).fill("0"),
    cb8255Byte: 0x80,
    cb8253Byte: 0x36,
    cb8259: { icw1: 0x13, icw2: 0x20, icw3: 0x04, icw4: 0x01, ocw1: 0x00, ocw2: 0x20 },
    activeDrill: null,
    drillStreak: 0,
    labs: [],
    activeLab: null,
    hintIndex: 0,
  };

  async function api(url, opts = {}) {
    const cfg = {
      method: opts.method || "GET",
      headers: { "Content-Type": "application/json" },
    };
    if (opts.body !== undefined) cfg.body = JSON.stringify(opts.body);
    const res = await fetch(url, cfg);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed (${res.status})`);
    }
    return data;
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 2600);
  }

  // ===================================================================
  // TOP-LEVEL TAB SWITCHING
  // ===================================================================
  function switchTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tabName);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `tab-${tabName}`);
    });
    if (tabName === "progress") loadProgressDashboard();
    if (tabName === "decoder" && !state.decCircuit) initDecoderTab();
    if (tabName === "cmdbyte") refreshCmdByteTab();
    if (tabName === "labs" && state.labs.length === 0) loadLabsList();
  }

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // ===================================================================
  // TAB 1: LIVE 8086 + HARDWARE SIMULATOR
  // ===================================================================
  async function initSimTab() {
    const data = await api("/api/sim/state");
    state.presets = data.presets || [];
    const sel = $("sim-preset-select");
    sel.innerHTML = state.presets
      .map((p) => `<option value="${p.id}">${p.title}</option>`)
      .join("");
    $("sim-code").value = data.source || (state.presets[0] ? state.presets[0].code : "");
    renderSimState(data);
  }

  function renderSimState(data) {
    state.sim = data;
    const cpu = data.cpu;
    const hw = data.hardware;

    // Error banner
    const errEl = $("sim-error-banner");
    if (cpu.last_error) {
      errEl.textContent = `Assembler / Runtime Error: ${cpu.last_error}`;
      errEl.classList.remove("hidden");
    } else {
      errEl.classList.add("hidden");
    }

    // Next line status
    const lineStatus = cpu.halted
      ? `HALTED after ${cpu.cycles} cycles`
      : `Next: Line ${cpu.next_line || "-"} — ${cpu.next_raw || ""}`;
    $("sim-line-indicator").textContent = lineStatus;
    $("cpu-cycle-badge").textContent = `Cycles: ${cpu.cycles}`;

    // Registers
    const rOrder = ["AX", "BX", "CX", "DX", "SI", "DI", "SP", "BP"];
    const halves = { AX: ["AH", "AL"], BX: ["BH", "BL"], CX: ["CH", "CL"], DX: ["DH", "DL"] };
    $("cpu-regs-grid").innerHTML = rOrder
      .map((r) => {
        const val = cpu.regs[r];
        const changed = state.prevRegs[r] !== undefined && state.prevRegs[r] !== val;
        let sub = `${val}`;
        if (halves[r]) {
          const [h, l] = halves[r];
          sub = `${h}:${cpu.regs8[h].toString(16).toUpperCase().padStart(2, "0")} ${l}:${cpu.regs8[l].toString(16).toUpperCase().padStart(2, "0")}`;
        }
        return `
          <div class="reg-cell ${changed ? "changed" : ""}">
            <span class="reg-name">${r}</span>
            <div>
              <span class="reg-val">${cpu.regs_hex[r]}</span>
              <span class="reg-sub">${sub}</span>
            </div>
          </div>`;
      })
      .join("");
    state.prevRegs = { ...cpu.regs };

    // Flags
    const flagKeys = ["ZF", "CF", "SF", "OF", "IF"];
    $("cpu-flags-row").innerHTML = flagKeys
      .map((f) => `<div class="flag-led ${cpu.flags[f] ? "on" : ""}">${f}=${cpu.flags[f]}</div>`)
      .join("");

    // Address bus & CS#
    const bus = hw.bus;
    const csBanner = $("bus-cs-banner");
    csBanner.className = "cs-banner " + (bus.direction === "IDLE" ? "cs-idle" : (bus.cs_active ? "cs-active" : "cs-inactive"));
    $("bus-cs-text").textContent =
      bus.direction === "IDLE"
        ? "BUS IDLE — Execute IN / OUT to inspect bus"
        : `${bus.direction} ${bus.port_hex} (${bus.value_hex}) → CS#=${bus.cs_active ? "0 (ACTIVE)" : "1"} | ${bus.chip_selected}: ${bus.register_name}`;

    $("bus-addr-leds").innerHTML = bus.address_bits
      .map((b, idx) => {
        const bitNum = 15 - idx;
        return `<div class="addr-bit ${b ? "high" : ""}"><span class="lbl">A${bitNum}</span><span class="val">${b}</span></div>`;
      })
      .join("");

    $("bus-ctrl-pills").innerHTML = `
      <span class="pill ${bus.mio_n === 0 ? "pill-cyan" : "pill-amber"}">M/IO#=${bus.mio_n}</span>
      <span class="pill ${bus.bhe_n === 0 ? "pill-green" : "pill-slate"}">BHE#=${bus.bhe_n}</span>
      <span class="pill ${bus.a0 === 0 ? "pill-cyan" : "pill-amber"}">A0=${bus.a0}</span>
      <span class="pill pill-slate">DATA=${bus.value_hex}</span>
    `;

    // Last instruction & stack
    $("cpu-last-ins").textContent = cpu.last_instruction
      ? `[L${cpu.last_instruction.line_no}] ${cpu.last_instruction.raw}`
      : "Ready to execute";
    $("cpu-stack-box").innerHTML = cpu.stack.length
      ? cpu.stack.map((s) => `<span class="pill pill-slate">${s.addr}: ${s.value}</span>`).join("")
      : `<span class="mono-dim">Stack empty (SP=${cpu.regs_hex.SP})</span>`;

    // IO Log
    const log = (hw.io_log || []).slice().reverse();
    $("sim-io-log").innerHTML = log.length
      ? log
          .map(
            (ev) => `
          <div class="io-log-row ${ev.cs_active ? "cs-hit" : "cs-miss"}">
            <span><strong>${ev.direction}</strong> ${ev.port_hex} &larr;&rarr; ${ev.value_hex}</span>
            <span>${ev.chip_selected} (${ev.register_name})</span>
          </div>`
          )
          .join("")
      : `<div class="mono-dim">No I/O transactions yet.</div>`;

    // Virtual Breadboard: 8255A
    renderPPI(hw.ppi);
    // Virtual Breadboard: 8253
    renderPIT(hw.pit);
    // Virtual Breadboard: 8259
    renderPIC(hw.pic);
  }

  function renderPPI(ppi) {
    $("ppi-ports-label").textContent = `PA=${ppi.ports.port_a} PB=${ppi.ports.port_b} PC=${ppi.ports.port_c} CW=${ppi.ports.control}`;
    $("ppi-cw-badge").textContent = `CW: ${ppi.control_word_hex} (M${ppi.group_a_mode}/M${ppi.group_b_mode})`;

    const portSpecs = [
      { key: "A", label: "Port A", data: ppi.port_a, dirUpper: ppi.directions.port_a, dirLower: ppi.directions.port_a },
      { key: "B", label: "Port B", data: ppi.port_b, dirUpper: ppi.directions.port_b, dirLower: ppi.directions.port_b },
      { key: "C", label: "Port C", data: ppi.port_c, dirUpper: ppi.directions.port_c_upper, dirLower: ppi.directions.port_c_lower },
    ];

    $("ppi-ports-ui").innerHTML = portSpecs
      .map((ps) => {
        const dirTag = ps.dirUpper === ps.dirLower ? ps.dirUpper : `U:${ps.dirUpper}/L:${ps.dirLower}`;
        const pinsHtml = ps.data.bits
          .map((bitVal, idx) => {
            const bitNum = 7 - idx;
            const isIn = (bitNum >= 4 ? ps.dirUpper : ps.dirLower) === "IN";
            return `
              <button class="pin-btn ${bitVal ? "on" : ""} ${isIn ? "is-in" : ""}"
                      data-ppi-port="${ps.key}" data-ppi-bit="${bitNum}" data-ppi-val="${bitVal}"
                      title="Click to toggle ${ps.label} input switch bit ${bitNum}">
                <span class="pin-led"></span>
                <span>P${ps.key}${bitNum}</span>
              </button>`;
          })
          .join("");
        return `
          <div class="ppi-port-row">
            <div class="ppi-port-top">
              <strong>${ps.label}</strong>
              <span class="pill ${dirTag.includes("OUT") ? "pill-green" : "pill-amber"}">${dirTag}</span>
              <span>${ps.data.hex}</span>
            </div>
            <div class="pin-strip">${pinsHtml}</div>
          </div>`;
      })
      .join("");

    $("ppi-bsr-note").textContent = ppi.last_bsr
      ? `Last BSR: ${ppi.last_bsr.action} PC${ppi.last_bsr.bit} (${ppi.last_bsr.word.toString(16).toUpperCase().padStart(2, "0")}h)`
      : "Dashed amber pins = INPUT switches (click any pin to toggle external input).";

    document.querySelectorAll("[data-ppi-port]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const port = btn.dataset.ppiPort;
        const bit = Number(btn.dataset.ppiBit);
        const cur = Number(btn.dataset.ppiVal);
        const res = await api("/api/sim/ppi/input", {
          method: "POST",
          body: { port, bit, high: cur === 0 },
        });
        renderSimState(res);
      });
    });
  }

  function renderPIT(pit) {
    $("pit-ports-label").textContent = `C0=${pit.ports.counter_0} CW=${pit.ports.control} (${(pit.clock_hz / 1e6).toFixed(2)} MHz)`;
    const c = pit.counters[state.activePitCounter];
    $("pit-counter-meta").innerHTML = `
      <div class="pit-kv"><span>MODE / RL</span><strong>M${c.mode} &bull; ${c.rl_label}</strong></div>
      <div class="pit-kv"><span>RELOAD / N</span><strong>${c.raw_reload_hex} (${c.effective_count || "--"})</strong></div>
      <div class="pit-kv"><span>OUTPUT f_out</span><strong>${c.output_freq_hz ? c.output_freq_hz + " Hz" : "Unloaded"}</strong></div>
    `;
    $("pit-waveform-host").innerHTML = window.StudioSVG.renderPitWaveformSVG(
      c.waveform,
      c.count_loaded ? { output_freq_hz: c.output_freq_hz, period_ms: c.period_ms } : null
    );
  }

  function renderPIC(pic) {
    $("pic-ports-label").textContent = `A0=0:${pic.ports.a0_0} A0=1:${pic.ports.a0_1} Base:${pic.vector_base_hex}`;
    const stBadge = $("pic-state-badge");
    stBadge.textContent = pic.init_state;
    stBadge.className = "pill " + (pic.ready ? "pill-green" : "pill-amber");

    const steps = [
      { k: "ICW1", val: pic.icw1, wait: pic.init_state === "UNINITIALIZED" },
      { k: "ICW2", val: pic.icw2, wait: pic.init_state === "WAIT_ICW2" },
      { k: "ICW3", val: pic.icw3, wait: pic.init_state === "WAIT_ICW3", skip: pic.icw1 !== null && pic.cascade_mode === "Single" },
      { k: "ICW4", val: pic.icw4, wait: pic.init_state === "WAIT_ICW4", skip: pic.icw1 !== null && !pic.ic4_required },
    ];
    $("pic-icw-track").innerHTML = steps
      .map((s) => {
        if (s.skip) return `<span class="icw-pill">${s.k}: skip</span>`;
        const cls = s.val !== null ? "done" : (s.wait ? "waiting" : "");
        const hx = s.val !== null ? s.val.toString(16).toUpperCase().padStart(2, "0") + "h" : "--";
        return `<span class="icw-pill ${cls}">${s.k}: ${hx}</span>`;
      })
      .join("");

    const banks = [
      { name: "IRR", data: pic.irr, cls: (b) => (b ? "irr-on" : "") },
      { name: "ISR", data: pic.isr, cls: (b) => (b ? "isr-on" : "") },
      { name: "IMR", data: pic.imr, cls: (b) => (b ? "imr-on" : "imr-open") },
    ];
    $("pic-regs-leds").innerHTML = banks
      .map((bk) => {
        const dots = bk.data.bits
          .map((b, i) => `<div class="pic-dot ${bk.cls(b)}">${7 - i}</div>`)
          .join("");
        return `<div class="pic-bank-row"><strong>${bk.name}</strong><div class="pic-dots">${dots}</div><span>${bk.data.hex}</span></div>`;
      })
      .join("");

    if (!$("pic-ir-buttons").children.length) {
      $("pic-ir-buttons").innerHTML = Array.from({ length: 8 }, (_, i) =>
        `<button class="ir-btn" data-fire-ir="${i}">IR${i}</button>`
      ).join("");
      document.querySelectorAll("[data-fire-ir]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const ir = Number(btn.dataset.fireIr);
          const autoIsr = $("pic-auto-isr").checked ? "MY_ISR" : null;
          const res = await api("/api/sim/pic/trigger", {
            method: "POST",
            body: { ir, invoke_isr_label: autoIsr },
          });
          renderSimState(res);
          const tr = res.trigger_result;
          $("pic-trigger-status").textContent = tr.accepted
            ? `IR${tr.ir} ACCEPTED → Vector ${tr.vector_hex} (IVT ${tr.ivt_address})${res.isr_executed ? " • Executed MY_ISR!" : ""}`
            : `IR${tr.ir} BLOCKED: ${tr.reason}`;
        });
      });
    }
  }

  // Simulator controls
  $("sim-preset-select").addEventListener("change", async (e) => {
    const preset = state.presets.find((p) => p.id === e.target.value);
    if (!preset) return;
    $("sim-code").value = preset.code;
    const res = await api("/api/sim/load", { method: "POST", body: { code: preset.code, reset_hardware: true } });
    renderSimState(res);
  });

  $("btn-sim-step").addEventListener("click", async () => {
    try {
      const res = await api("/api/sim/step", { method: "POST", body: { code: $("sim-code").value } });
      renderSimState(res);
    } catch (e) {
      $("sim-error-banner").textContent = e.message;
      $("sim-error-banner").classList.remove("hidden");
    }
  });

  $("btn-sim-run").addEventListener("click", async () => {
    try {
      const res = await api("/api/sim/run", { method: "POST", body: { code: $("sim-code").value, reset_hardware: true } });
      renderSimState(res);
    } catch (e) {
      $("sim-error-banner").textContent = e.message;
      $("sim-error-banner").classList.remove("hidden");
    }
  });

  $("btn-sim-reset").addEventListener("click", async () => {
    const res = await api("/api/sim/reset", { method: "POST" });
    renderSimState(res);
  });

  $("btn-sim-buscfg-toggle").addEventListener("click", () => {
    $("sim-buscfg-box").classList.toggle("hidden");
  });

  $("btn-sim-apply-cfg").addEventListener("click", async () => {
    const body = {
      ppi_base: parseInt($("cfg-ppi-base").value, 16),
      ppi_step: Number($("cfg-ppi-step").value),
      pit_base: parseInt($("cfg-pit-base").value, 16),
      pit_step: Number($("cfg-pit-step").value),
      pit_clock_hz: Number($("cfg-pit-clk").value),
      pic_base: parseInt($("cfg-pic-base").value, 16),
      pic_step: Number($("cfg-pic-step").value),
    };
    const res = await api("/api/sim/config", { method: "POST", body });
    renderSimState(res);
    showToast("Updated hardware bus port mapping!");
  });

  $("pit-counter-tabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-counter]");
    if (!btn) return;
    state.activePitCounter = Number(btn.dataset.counter);
    document.querySelectorAll("#pit-counter-tabs .mini-tab").forEach((b) =>
      b.classList.toggle("active", Number(b.dataset.counter) === state.activePitCounter)
    );
    if (state.sim) renderPIT(state.sim.hardware.pit);
  });

  $("btn-pic-eoi").addEventListener("click", async () => {
    const res = await api("/api/sim/pic/eoi", { method: "POST", body: { word: 0x20 } });
    renderSimState(res);
    showToast("Sent Non-Specific EOI (20h) to 8259A A0=0");
  });

  $("sim-code").addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.key === "Enter") {
      e.preventDefault();
      $("btn-sim-run").click();
    } else if (e.key === "F10") {
      e.preventDefault();
      $("btn-sim-step").click();
    }
  });

  // ===================================================================
  // TAB 2: ADDRESS & CHIP-SELECT LAB
  // ===================================================================
  document.querySelectorAll("[data-decmode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const m = btn.dataset.decmode;
      document.querySelectorAll("[data-decmode]").forEach((b) => b.classList.toggle("active", b === btn));
      $("dec-explorer-view").classList.toggle("hidden", m !== "explorer");
      $("dec-quiz-view").classList.toggle("hidden", m !== "quiz");
      if (m === "quiz" && !state.quizPuzzle) loadNewDecoderQuiz();
    });
  });

  async function initDecoderTab() {
    const data = await api("/api/decoder/presets");
    state.decPresets = data.presets;
    const sel = $("dec-preset-select");
    sel.innerHTML = state.decPresets.map((c, idx) => `<option value="${idx}">${c.title}</option>`).join("");
    selectExplorerCircuit(0);
  }

  function selectExplorerCircuit(idx) {
    const c = state.decPresets[idx];
    state.decCircuit = c;
    state.decAddr = c.base_address;
    state.decBhe = c.bus_mode === "odd" ? 0 : 1;
    state.decMio = 0;
    renderQuickPorts();
    evaluateExplorer();
  }

  function renderQuickPorts() {
    const c = state.decCircuit;
    $("dec-quick-ports").innerHTML = c.ports
      .map((p) => `<button class="btn btn-sm btn-ghost" data-snap-addr="${p.address}">${p.register} (${p.hex})</button>`)
      .join("");
    document.querySelectorAll("[data-snap-addr]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.decAddr = Number(btn.dataset.snapAddr);
        state.decBhe = state.decCircuit.bus_mode === "odd" ? 0 : 1;
        state.decMio = 0;
        evaluateExplorer();
      });
    });
  }

  async function evaluateExplorer() {
    const res = await api("/api/decoder/evaluate", {
      method: "POST",
      body: {
        circuit: state.decCircuit,
        address: state.decAddr,
        bhe_n: state.decBhe,
        mio_n: state.decMio,
      },
    });
    const ev = res.evaluation;
    $("dec-hex-readout").textContent = ev.address_hex;

    const bheBtn = $("btn-dec-bhe");
    bheBtn.textContent = `BHE# = ${state.decBhe}`;
    bheBtn.className = `sig-switch ${state.decBhe ? "sig-high" : "sig-low"}`;

    const mioBtn = $("btn-dec-mio");
    mioBtn.textContent = `M/IO# = ${state.decMio} (${state.decMio ? "MEM" : "I/O"})`;
    mioBtn.className = `sig-switch ${state.decMio ? "sig-high" : "sig-low"}`;

    $("dec-addr-switches").innerHTML = ev.bits
      .map((b, idx) => {
        const bitNum = 15 - idx;
        return `
          <button class="addr-sw ${b ? "sw-1" : ""}" data-flip-bit="${bitNum}">
            <span class="bit-name">A${bitNum}</span>
            <span class="bit-val">${b}</span>
          </button>`;
      })
      .join("");
    document.querySelectorAll("[data-flip-bit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const bitNum = Number(btn.dataset.flipBit);
        state.decAddr ^= 1 << bitNum;
        evaluateExplorer();
      });
    });

    $("dec-svg-host").innerHTML = window.StudioSVG.renderDecoderSchematicSVG(state.decCircuit, ev);

    const csBox = $("dec-cs-status");
    csBox.className = `cs-banner ${ev.cs_active ? "cs-active" : "cs-inactive"}`;
    csBox.innerHTML = `<span class="cs-dot"></span><span>${
      ev.cs_active
        ? `CS# = 0 (ACTIVE!) → Selected ${state.decCircuit.chip} ${ev.selected_register}`
        : `CS# = 1 (INACTIVE) — ${ev.inactive_reasons.join(" | ")}`
    }</span>`;

    $("dec-port-table").innerHTML = `
      <table>
        <thead><tr><th>Register</th><th>Hex (X=0)</th><th>Binary Pattern (A15..A0)</th></tr></thead>
        <tbody>
          ${state.decCircuit.ports
            .map(
              (p) => `
            <tr class="${ev.cs_active && ev.selected_register_index === p.index ? "active-row" : ""}">
              <td>${p.register}</td>
              <td>${p.hex}</td>
              <td>${p.pattern_str}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }

  $("dec-preset-select").addEventListener("change", (e) => selectExplorerCircuit(Number(e.target.value)));
  $("btn-dec-bhe").addEventListener("click", () => { state.decBhe ^= 1; evaluateExplorer(); });
  $("btn-dec-mio").addEventListener("click", () => { state.decMio ^= 1; evaluateExplorer(); });

  // Quiz Mode
  async function loadNewDecoderQuiz(overrideOpts = null) {
    const body = overrideOpts || {
      bus_mode: $("quiz-bus-mode").value || null,
      topology: $("quiz-topology").value || null,
      chip: $("quiz-chip").value || null,
      allow_partial: $("quiz-partial").checked,
    };
    const data = await api("/api/decoder/quiz/new", { method: "POST", body });
    renderDecoderQuizPuzzle(data.puzzle);
  }

  function renderDecoderQuizPuzzle(puzzle) {
    state.quizPuzzle = puzzle;
    state.quizBits = Array(16).fill("0");
    $("quiz-title-bar").textContent = `Decode this circuit: ${puzzle.title}`;
    $("quiz-svg-host").innerHTML = window.StudioSVG.renderDecoderSchematicSVG(puzzle, puzzle.reference_eval);
    $("quiz-feedback").classList.add("hidden");
    $("quiz-walkthrough-box").classList.add("hidden");
    renderQuizBitMatrix();

    $("quiz-port-inputs").innerHTML = puzzle.ports
      .map((p, i) => `<label>${p.register}<input type="text" data-qport="${i}" placeholder="e.g. 0300h" /></label>`)
      .join("");
  }

  function renderQuizBitMatrix(gradeResults = null) {
    const cycle = { "0": "1", "1": "X", "X": "0" };
    $("quiz-bit-matrix").innerHTML = state.quizBits
      .map((val, idx) => {
        const bitNum = 15 - idx;
        let gCls = "";
        if (gradeResults && gradeResults[idx]) {
          gCls = gradeResults[idx].correct ? "grade-ok" : "grade-bad";
        }
        return `
          <button class="matrix-cell v-${val} ${gCls}" data-qbit="${idx}">
            <span class="lbl">A${bitNum}</span>
            <span class="val">${val}</span>
          </button>`;
      })
      .join("");
    document.querySelectorAll("[data-qbit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.dataset.qbit);
        state.quizBits[i] = cycle[state.quizBits[i]] || "0";
        renderQuizBitMatrix();
      });
    });
  }

  $("btn-quiz-new").addEventListener("click", () => loadNewDecoderQuiz());
  $("btn-quiz-grade").addEventListener("click", async () => {
    if (!state.quizPuzzle) return;
    const ports = Array.from(document.querySelectorAll("[data-qport]")).map((el) => el.value);
    const data = await api("/api/decoder/quiz/grade", {
      method: "POST",
      body: { puzzle_id: state.quizPuzzle.id, bits: state.quizBits, ports },
    });
    const r = data.result;
    renderQuizBitMatrix(r.bit_results);
    const fb = $("quiz-feedback");
    fb.classList.remove("hidden");
    fb.innerHTML = `
      <div style="font-weight:700;color:${r.passed ? "var(--green)" : "var(--red)"};margin-bottom:6px;">
        ${r.passed ? "100% PASS! Exact decode." : `Score: ${r.score_pct}% — Bits: ${r.bits_correct}/16, Ports: ${r.ports_correct}/${r.total_ports}`}
      </div>
      ${r.wrong_bits.length ? `<div class="mono-dim">Wrong bits: ${r.wrong_bits.join(", ")}</div>` : ""}
      <div style="margin-top:6px;display:flex;gap:8px;flex-wrap:wrap;">
        ${r.port_results
          .map(
            (pr) => `<span class="pill ${pr.correct ? "pill-green" : "pill-red"}">${pr.register}: ${pr.submitted} ${pr.correct ? "✓" : "(exp " + pr.expected_hex + ")"}</span>`
          )
          .join("")}
      </div>`;
  });

  $("btn-quiz-walkthrough").addEventListener("click", () => {
    if (!state.quizPuzzle) return;
    const box = $("quiz-walkthrough-box");
    box.innerHTML = state.quizPuzzle.walkthrough.map((s) => `<div>${s}</div>`).join("");
    box.classList.toggle("hidden");
  });

  // ===================================================================
  // TAB 3: COMMAND BYTE & TIMING STUDIO
  // ===================================================================
  document.querySelectorAll("[data-cbmode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const m = btn.dataset.cbmode;
      document.querySelectorAll("[data-cbmode]").forEach((b) => b.classList.toggle("active", b === btn));
      ["8255", "8253", "8259", "drill"].forEach((k) => {
        $(`cb-${k}-view`).classList.toggle("hidden", k !== m);
      });
      if (m === "8255") updateCB8255();
      if (m === "8253") updateCB8253();
      if (m === "8259") updateCB8259();
      if (m === "drill" && !state.activeDrill) loadNewDrill();
    });
  });

  function refreshCmdByteTab() {
    updateCB8255();
    updateCB8253();
    updateCB8259();
  }

  async function updateCB8255() {
    const d = await api("/api/cmdbyte/decode/8255", { method: "POST", body: { byte: state.cb8255Byte } });
    $("cb8255-hex").textContent = d.hex;
    $("cb8255-bin").textContent = d.binary + "b";
    const hints = d.kind === "MODE_SET"
      ? ["ModeSet", "GA1", "GA0", "PA", "PCU", "GB", "PB", "PCL"]
      : ["BSR=0", "0", "0", "0", "B2", "B1", "B0", "S/R"];

    $("cb8255-bits").innerHTML = d.bits
      .map(
        (b, i) => `
        <button class="bit-tile ${b ? "on" : ""}" data-cb8255-bit="${7 - i}">
          <span class="b-pos">D${7 - i}</span>
          <span class="b-val">${b}</span>
          <span class="b-hint">${hints[i]}</span>
        </button>`
      )
      .join("");
    document.querySelectorAll("[data-cb8255-bit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.cb8255Byte ^= 1 << Number(btn.dataset.cb8255Bit);
        updateCB8255();
      });
    });
    $("cb8255-summary").textContent = d.summary;
    $("cb8255-fields").innerHTML = d.fields
      .map((f) => `<div class="field-card"><span class="fc-bits">${f.bits}</span><span class="fc-val">${f.val}</span><div class="fc-desc">${f.meaning}</div></div>`)
      .join("");
  }

  document.querySelectorAll("[data-cb8255]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cb8255Byte = Number(btn.dataset.cb8255);
      updateCB8255();
    });
  });

  async function updateCB8253() {
    const clk = Number($("cb8253-clk").value) || 1000000;
    const rawStr = $("cb8253-reload").value.trim().toUpperCase();
    let reload = 1000;
    if (rawStr.endsWith("H")) reload = parseInt(rawStr.slice(0, -1), 16) || 0;
    else if (rawStr.startsWith("0X")) reload = parseInt(rawStr.slice(2), 16) || 0;
    else reload = parseInt(rawStr, 10);
    if (Number.isNaN(reload) || reload < 0) reload = 0;

    const d = await api("/api/cmdbyte/decode/8253", {
      method: "POST",
      body: { byte: state.cb8253Byte, clock_hz: clk, reload_raw: reload & 0xffff },
    });
    $("cb8253-hex").textContent = d.hex;
    const hints = ["SC1", "SC0", "RL1", "RL0", "M2", "M1", "M0", "BCD"];
    $("cb8253-bits").innerHTML = d.bits
      .map(
        (b, i) => `
        <button class="bit-tile ${b ? "on" : ""}" data-cb8253-bit="${7 - i}">
          <span class="b-pos">D${7 - i}</span>
          <span class="b-val">${b}</span>
          <span class="b-hint">${hints[i]}</span>
        </button>`
      )
      .join("");
    document.querySelectorAll("[data-cb8253-bit]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.cb8253Byte ^= 1 << Number(btn.dataset.cb8253Bit);
        updateCB8253();
      });
    });

    $("cb8253-summary").textContent = d.warnings.length ? `⚠ ${d.warnings.join(" | ")}` : d.summary;
    $("cb8253-waveform").innerHTML = window.StudioSVG.renderPitWaveformSVG(d.waveform, d.timing);
    $("cb8253-fields").innerHTML = d.fields
      .map((f) => `<div class="field-card"><span class="fc-bits">${f.bits}</span><span class="fc-val">${f.val}</span><div class="fc-desc">${f.meaning}</div></div>`)
      .join("");
  }

  document.querySelectorAll("[data-cb8253]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.cb8253Byte = Number(btn.dataset.cb8253);
      updateCB8253();
    });
  });
  $("btn-cb8253-update").addEventListener("click", updateCB8253);

  $("btn-calc-8253").addEventListener("click", async () => {
    const clk = Number($("calc-clk").value);
    const freq = $("calc-freq").value ? Number($("calc-freq").value) : null;
    const delay = $("calc-delay").value ? Number($("calc-delay").value) : null;
    const bcd = $("calc-bcd").checked;
    try {
      const r = await api("/api/cmdbyte/calc/8253", {
        method: "POST",
        body: { clock_hz: clk, target_freq_hz: freq, target_delay_ms: delay, bcd },
      });
      $("calc-8253-result").innerHTML = `
        <div><strong>Formula:</strong> ${r.formula}</div>
        <div><strong>Count N:</strong> ${r.count_n.toLocaleString()} (max single: ${r.max_single_count.toLocaleString()})</div>
        ${
          r.needs_cascade
            ? `<div style="color:var(--amber);"><strong>CASCADE REQUIRED!</strong> Load Counter A = ${r.cascade_suggestion.counter_a}, Counter B = ${r.cascade_suggestion.counter_b} (product ${r.cascade_suggestion.product.toLocaleString()})</div>`
            : `<div style="color:var(--green);"><strong>Reload Value:</strong> ${r.reload_hex} &rarr; LSB = ${r.lsb_hex}, MSB = ${r.msb_hex}</div>`
        }
        <div><strong>Actual f_out:</strong> ${r.actual_freq_hz} Hz | <strong>Period:</strong> ${r.actual_delay_ms} ms</div>
      `;
    } catch (e) {
      $("calc-8253-result").innerHTML = `<span style="color:var(--red);">${e.message}</span>`;
    }
  });

  async function updateCB8259() {
    const d = await api("/api/cmdbyte/decode/8259", {
      method: "POST",
      body: { ...state.cb8259, is_master: $("cb8259-master").checked },
    });
    const rows = [
      { key: "icw1", title: "ICW1 (A0=0)", hints: ["0", "0", "0", "1", "LTIM", "ADI", "SNGL", "IC4"] },
      { key: "icw2", title: "ICW2 (A0=1)", hints: ["T7", "T6", "T5", "T4", "T3", "0", "0", "0"] },
      { key: "icw3", title: "ICW3 (A0=1)", hints: ["S7", "S6", "S5", "S4", "S3", "S2", "S1", "S0"] },
      { key: "icw4", title: "ICW4 (A0=1)", hints: ["0", "0", "0", "SFNM", "BUF", "M/S", "AEOI", "8086"] },
      { key: "ocw1", title: "OCW1 IMR (A0=1)", hints: ["M7", "M6", "M5", "M4", "M3", "M2", "M1", "M0"] },
      { key: "ocw2", title: "OCW2 EOI (A0=0)", hints: ["R", "SL", "EOI", "0", "0", "L2", "L1", "L0"] },
    ];
    $("cb8259-editors").innerHTML = rows
      .map((rw) => {
        const info = d[rw.key];
        const tiles = info.bits
          .map(
            (b, i) => `
            <button class="bit-tile ${b ? "on" : ""}" style="padding:4px 2px;" data-pic-key="${rw.key}" data-pic-bit="${7 - i}">
              <span class="b-pos">${rw.hints[i]}</span>
              <span class="b-val" style="font-size:13px;">${b}</span>
            </button>`
          )
          .join("");
        return `
          <div class="icw-row-card">
            <div class="icw-row-head"><strong>${rw.title}</strong><span class="pill pill-cyan">${info.hex}</span></div>
            <div class="bit-switchboard">${tiles}</div>
          </div>`;
      })
      .join("");
    document.querySelectorAll("[data-pic-key]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const k = btn.dataset.picKey;
        const bit = Number(btn.dataset.picBit);
        state.cb8259[k] ^= 1 << bit;
        updateCB8259();
      });
    });

    const warn = $("cb8259-warnings");
    if (d.warnings.length) {
      warn.textContent = d.warnings.join(" | ");
      warn.classList.remove("hidden");
    } else {
      warn.classList.add("hidden");
    }

    $("cb8259-checklist").innerHTML = d.checklist
      .map(
        (c) => `
        <div class="chk-item ${c.required === false && c.detail.startsWith("Skipped") ? "skipped" : ""}">
          <div><strong>${c.step}</strong> <code>${c.port}</code> &mdash; ${c.detail}</div>
          <span class="pill pill-cyan">${c.hex}</span>
        </div>`
      )
      .join("");

    $("cb8259-ivt").innerHTML = `
      <table>
        <thead><tr><th>Line</th><th>Vector Type</th><th>IVT Address</th><th>IMR Status</th></tr></thead>
        <tbody>
          ${d.ivt
            .map(
              (r) => `
            <tr class="${r.enabled ? "active-row" : ""}">
              <td>${r.ir}</td><td>${r.vector_hex}</td><td>${r.ivt_address}</td><td>${r.enabled ? "ENABLED" : "MASKED"}</td>
            </tr>`
            )
            .join("")}
        </tbody>
      </table>`;
  }
  $("cb8259-master").addEventListener("change", updateCB8259);

  // Speed Drills
  async function loadNewDrill(overrideOpts = null) {
    const body = overrideOpts || {
      chip: $("drill-chip").value || null,
      direction: $("drill-dir").value || null,
    };
    const data = await api("/api/cmdbyte/drill/new", { method: "POST", body });
    renderDrill(data.drill);
  }

  function renderDrill(drill) {
    state.activeDrill = drill;
    $("drill-prompt-box").textContent = `[${drill.chip} • ${drill.direction.toUpperCase()}] ${drill.prompt}`;
    $("drill-result-box").classList.add("hidden");

    const area = $("drill-answer-area");
    if (drill.direction === "encode") {
      area.innerHTML = `
        <div class="toolbar">
          <input id="drill-input" type="text" placeholder="Enter hex (e.g. 80h, 0Bh) or 8-bit binary" style="width:310px;" />
          <button id="btn-drill-submit" class="btn btn-green">Check Answer</button>
        </div>`;
      const inp = $("drill-input");
      inp.focus();
      $("btn-drill-submit").addEventListener("click", () => submitDrillAnswer(inp.value));
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") submitDrillAnswer(inp.value); });
    } else {
      area.innerHTML = (drill.choices || [])
        .map((ch) => `<button class="drill-choice-btn" data-choice="${ch.replace(/"/g, "&quot;")}">${ch}</button>`)
        .join("");
      document.querySelectorAll("[data-choice]").forEach((b) => {
        b.addEventListener("click", () => submitDrillAnswer(b.dataset.choice));
      });
    }
  }

  async function submitDrillAnswer(answer) {
    if (!state.activeDrill) return;
    const data = await api("/api/cmdbyte/drill/grade", {
      method: "POST",
      body: { drill_id: state.activeDrill.id, answer },
    });
    const r = data.result;
    state.drillStreak = r.correct ? state.drillStreak + 1 : 0;
    $("drill-streak-pill").textContent = `Streak: ${state.drillStreak}`;
    const box = $("drill-result-box");
    box.classList.remove("hidden");
    const diffs = (r.bit_diffs || [])
      .map(
        (d) => `
        <div class="diff-cell ${d.match ? "diff-ok" : "diff-bad"}">
          <div>${d.bit}</div>
          <div>Exp:${d.expected} / You:${d.actual ?? "?"}</div>
        </div>`
      )
      .join("");
    box.innerHTML = `
      <div style="font-weight:800;color:${r.correct ? "var(--green)" : "var(--red)"};margin-bottom:5px;">
        ${r.correct ? "✓ CORRECT!" : `✗ INCORRECT — Expected ${r.expected} (You submitted: ${r.submitted})`}
      </div>
      <div class="mono-dim">${r.explanation}</div>
      ${diffs ? `<div class="bit-diff-grid">${diffs}</div>` : ""}
    `;
  }
  $("btn-drill-new").addEventListener("click", () => loadNewDrill());

  // ===================================================================
  // TAB 4: 24 GUIDED CODING LABS
  // ===================================================================
  async function loadLabsList(selectId = null) {
    const data = await api("/api/labs");
    state.labs = data.labs;
    const doneCount = state.labs.filter((l) => l.passed).length;
    $("labs-count-pill").textContent = `${doneCount}/${state.labs.length}`;
    $("hdr-lab-badge").textContent = `Labs: ${doneCount}/${state.labs.length}`;

    let lastUnit = 0;
    let html = "";
    for (const lab of state.labs) {
      if (lab.unit !== lastUnit) {
        html += `<div class="unit-heading">${lab.unit_name}</div>`;
        lastUnit = lab.unit;
      }
      const active = state.activeLab && state.activeLab.id === lab.id;
      html += `
        <button class="lab-nav-item ${lab.passed ? "done" : ""} ${active ? "active" : ""}" data-lab-id="${lab.id}">
          <span>${String(lab.number).padStart(2, "0")}. ${lab.title}</span>
          <span class="lab-check">${lab.passed ? "✓" : "○"}</span>
        </button>`;
    }
    $("labs-list").innerHTML = html;
    document.querySelectorAll("[data-lab-id]").forEach((btn) => {
      btn.addEventListener("click", () => selectLab(btn.dataset.labId));
    });

    if (selectId) await selectLab(selectId);
    else if (!state.activeLab && state.labs.length) await selectLab(state.labs[0].id);
  }

  async function selectLab(labId) {
    const data = await api(`/api/labs/${labId}`);
    const lab = data.lab;
    state.activeLab = lab;
    state.hintIndex = 0;

    $("lab-unit-tag").textContent = lab.unit_name;
    $("lab-diff-tag").textContent = lab.difficulty;
    $("lab-title").textContent = `Lab ${lab.number}: ${lab.title}`;
    $("lab-objective").textContent = lab.objective;
    $("lab-hw-brief").textContent = lab.hardware_brief;
    $("lab-code-editor").value = lab.saved_code || lab.starter_code;
    $("lab-hint-box").classList.add("hidden");
    $("lab-export-box").classList.add("hidden");
    $("lab-verify-results").classList.add("hidden");

    document.querySelectorAll("[data-lab-id]").forEach((b) =>
      b.classList.toggle("active", b.dataset.labId === labId)
    );
  }

  $("btn-lab-verify").addEventListener("click", async () => {
    if (!state.activeLab) return;
    const code = $("lab-code-editor").value;
    const res = await api(`/api/labs/${state.activeLab.id}/verify`, { method: "POST", body: { code } });
    const box = $("lab-verify-results");
    box.classList.remove("hidden");
    box.innerHTML = `
      <div style="font-weight:800;font-size:14px;color:${res.passed ? "var(--green)" : "var(--red)"};">
        ${res.passed ? "★ ALL HARDWARE CHECKS PASSED!" : "✗ SOME CHECKS FAILED — Inspect results below"}
      </div>
      ${res.checks
        .map(
          (c) => `
        <div class="check-row ${c.passed ? "pass" : "fail"}">
          <span><strong>${c.passed ? "✓" : "✗"}</strong> ${c.label}</span>
          <span class="mono-dim">${c.detail}</span>
        </div>`
        )
        .join("")}
    `;
    await loadLabsList(state.activeLab.id);
    // Keep verify results visible after sidebar refresh
    box.classList.remove("hidden");
  });

  $("btn-lab-save").addEventListener("click", async () => {
    if (!state.activeLab) return;
    await api(`/api/labs/${state.activeLab.id}/save`, { method: "POST", body: { code: $("lab-code-editor").value } });
    showToast("Saved lab code to SQLite!");
  });

  $("btn-lab-hint").addEventListener("click", () => {
    if (!state.activeLab || !state.activeLab.hints.length) return;
    const hint = state.activeLab.hints[state.hintIndex % state.activeLab.hints.length];
    state.hintIndex++;
    const box = $("lab-hint-box");
    box.textContent = `Hint ${((state.hintIndex - 1) % state.activeLab.hints.length) + 1}/${state.activeLab.hints.length}: ${hint}`;
    box.classList.remove("hidden");
  });

  $("btn-lab-solution").addEventListener("click", () => {
    if (!state.activeLab) return;
    $("lab-code-editor").value = state.activeLab.solution_code;
    showToast("Loaded emu8086 reference solution");
  });

  $("btn-lab-reset").addEventListener("click", () => {
    if (!state.activeLab) return;
    $("lab-code-editor").value = state.activeLab.starter_code;
  });

  $("btn-lab-export").addEventListener("click", async () => {
    if (!state.activeLab) return;
    const res = await api(`/api/labs/${state.activeLab.id}/export`, {
      method: "POST",
      body: { code: $("lab-code-editor").value },
    });
    const box = $("lab-export-box");
    box.textContent = `Exported emu8086 .asm file → exports/${res.filename}`;
    box.classList.remove("hidden");
    showToast(`Saved exports/${res.filename}`);
  });

  $("btn-lab-to-sim").addEventListener("click", async () => {
    if (!state.activeLab) return;
    const cfg = state.activeLab.bus_config;
    await api("/api/sim/config", { method: "POST", body: cfg });
    for (const [portName, val] of Object.entries(state.activeLab.initial_inputs || {})) {
      await api("/api/sim/ppi/input", { method: "POST", body: { port: portName, value: val } });
    }
    const code = $("lab-code-editor").value;
    $("sim-code").value = code;
    const st = await api("/api/sim/load", { method: "POST", body: { code, reset_hardware: true } });
    renderSimState(st);
    switchTab("sim");
    showToast(`Loaded Lab ${state.activeLab.number} + port map into Live Simulator!`);
  });

  // ===================================================================
  // TAB 5: PROGRESS & WEAK SPOTS
  // ===================================================================
  async function loadProgressDashboard() {
    const d = await api("/api/progress");
    const s = d.summary;
    $("hdr-lab-badge").textContent = `Labs: ${s.labs_completed}/${s.total_labs}`;

    $("prog-kpis").innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Guided Labs Mastered</div><div class="kpi-val" style="color:var(--green);">${s.labs_completed} / ${s.total_labs}</div></div>
      <div class="kpi-card"><div class="kpi-label">Overall Accuracy</div><div class="kpi-val">${s.overall_accuracy_pct}%</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Graded Attempts</div><div class="kpi-val">${s.total_attempts}</div></div>
      <div class="kpi-card"><div class="kpi-label">Weakest Focus</div><div class="kpi-val" style="font-size:15px;color:var(--amber);">${d.weakest_topics[0] ? d.weakest_topics[0].topic : "None yet!"}</div></div>
    `;

    $("prog-topics-list").innerHTML = d.topics.length
      ? d.topics
          .map(
            (t) => `
          <div class="mastery-row">
            <div class="mastery-top">
              <strong>${t.topic}</strong>
              <div style="display:flex;gap:7px;align-items:center;">
                <span class="mono-dim">${t.correct}/${t.attempts} (${t.mastery_pct}%)</span>
                <button class="btn btn-sm btn-cyan" data-drill-topic="${t.topic}">Review</button>
              </div>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${t.mastery_pct}%;background:${t.mastery_pct < 60 ? "var(--red)" : (t.mastery_pct < 85 ? "var(--amber)" : "var(--green)")};"></div></div>
          </div>`
          )
          .join("")
      : `<div class="mono-dim">Complete any quiz, drill, or guided lab to track mastery here.</div>`;

    document.querySelectorAll("[data-drill-topic]").forEach((btn) => {
      btn.addEventListener("click", () => launchTargetedReview(btn.dataset.drillTopic));
    });

    $("prog-weak-bits").innerHTML = d.weak_bits.length
      ? d.weak_bits.map((wb) => `<span class="weak-bit-chip">${wb.category} &bull; ${wb.bit_label} (${wb.miss_count}x)</span>`).join("")
      : `<span class="mono-dim">No missed bits logged yet.</span>`;

    $("prog-mistakes").innerHTML = d.recent_mistakes.length
      ? d.recent_mistakes
          .map(
            (m) => `
          <div class="mistake-card">
            <div><strong>[${m.topic}]</strong> ${m.prompt}</div>
            <div class="mono-dim">Expected: ${m.expected} &bull; You: ${m.submitted}</div>
          </div>`
          )
          .join("")
      : `<div class="mono-dim">Clean slate — zero recent mistakes!</div>`;
  }

  async function launchTargetedReview(topic = null) {
    const data = await api("/api/progress/targeted-drill", { method: "POST", body: { topic } });
    if (data.kind === "decoder") {
      switchTab("decoder");
      document.querySelector('[data-decmode="quiz"]').click();
      renderDecoderQuizPuzzle(data.puzzle);
      showToast(`Targeted Decoder Review: ${data.topic}`);
    } else {
      switchTab("cmdbyte");
      document.querySelector('[data-cbmode="drill"]').click();
      renderDrill(data.drill);
      showToast(`Targeted Command-Byte Review: ${data.topic}`);
    }
  }

  $("btn-prog-targeted").addEventListener("click", () => launchTargetedReview(null));
  $("btn-prog-refresh").addEventListener("click", loadProgressDashboard);
  $("btn-prog-reset").addEventListener("click", async () => {
    await api("/api/progress/reset", { method: "POST" });
    await loadProgressDashboard();
    await loadLabsList();
    showToast("Progress statistics reset.");
  });

  // ===================================================================
  // BOOTSTRAP
  // ===================================================================
  async function boot() {
    await initSimTab();
    await loadLabsList();
    // Run initial count calculator preview
    $("btn-calc-8253").click();
  }

  boot().catch((err) => {
    console.error("Studio boot failed:", err);
  });
})();
