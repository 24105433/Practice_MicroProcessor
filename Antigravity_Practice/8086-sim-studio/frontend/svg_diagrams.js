/* =====================================================================
   Interactive SVG Renderers:
   1. Intel 8253 PIT Oscilloscope Waveform (Modes 0–5)
   2. 8086 Address Decoder Schematics (74LS138, NAND Gate, OR Gate)
      with live HIGH/LOW wire coloring and active-low CS# glow
   ===================================================================== */

(function (global) {
  "use strict";

  const C_HIGH = "#f59e0b";    // Logic 1 (Amber)
  const C_LOW = "#38bdf8";     // Logic 0 (Cyan)
  const C_CS_ON = "#22e58b";   // Active-low CS# asserted (Phosphor Green)
  const C_CS_OFF = "#475569";  // Inactive CS# (Slate)
  const C_GRID = "#162236";

  function wireColor(val) {
    return val ? C_HIGH : C_LOW;
  }

  /**
   * Render an oscilloscope-style SVG waveform for Intel 8253 Modes 0–5.
   */
  function renderPitWaveformSVG(waveform, timingMeta = null) {
    if (!waveform || !waveform.out || !waveform.out.length) {
      return `<div style="padding:18px;color:#64779a;font-family:monospace;text-align:center;">No counter configured yet.</div>`;
    }

    const W = 540;
    const H = 148;
    const padL = 56;
    const padR = 16;
    const n = waveform.out.length;
    const stepX = (W - padL - padR) / n;

    // Background oscilloscope graticule
    let grid = "";
    for (let i = 0; i <= n; i++) {
      const x = padL + i * stepX;
      grid += `<line x1="${x.toFixed(1)}" y1="16" x2="${x.toFixed(1)}" y2="${H - 22}" stroke="${C_GRID}" stroke-width="1" />`;
    }

    // CLK square pulses (y: 22..36)
    let clkPts = [];
    for (let i = 0; i < n; i++) {
      const x0 = padL + i * stepX;
      const xm = x0 + stepX * 0.5;
      const x1 = x0 + stepX;
      clkPts.push(`${x0.toFixed(1)},36 ${x0.toFixed(1)},22 ${xm.toFixed(1)},22 ${xm.toFixed(1)},36 ${x1.toFixed(1)},36`);
    }

    // GATE trace (y: 52..68)
    let gatePts = [];
    const gate = waveform.gate || Array(n).fill(1);
    for (let i = 0; i < n; i++) {
      const x0 = padL + i * stepX;
      const x1 = x0 + stepX;
      const y = gate[i] ? 52 : 68;
      if (i > 0 && gate[i] !== gate[i - 1]) {
        const py = gate[i - 1] ? 52 : 68;
        gatePts.push(`${x0.toFixed(1)},${py}`);
      }
      gatePts.push(`${x0.toFixed(1)},${y} ${x1.toFixed(1)},${y}`);
    }

    // OUT trace (y: 84..116)
    let outPts = [];
    const out = waveform.out;
    for (let i = 0; i < n; i++) {
      const x0 = padL + i * stepX;
      const x1 = x0 + stepX;
      const y = out[i] ? 84 : 116;
      if (i > 0 && out[i] !== out[i - 1]) {
        const py = out[i - 1] ? 84 : 116;
        outPts.push(`${x0.toFixed(1)},${py}`);
      }
      outPts.push(`${x0.toFixed(1)},${y} ${x1.toFixed(1)},${y}`);
    }

    const scaleNote = waveform.scaled
      ? `Visual N=${waveform.count_visual} (True N=${waveform.count_true})`
      : `N = ${waveform.count_true} clocks`;
    const freqText = timingMeta && timingMeta.output_freq_hz != null
      ? `f_out = ${timingMeta.output_freq_hz} Hz | T = ${timingMeta.period_ms} ms`
      : waveform.mode_name;

    return `
      <svg viewBox="0 0 ${W} ${H}" width="100%" height="100%" style="display:block;">
        <rect x="0" y="0" width="${W}" height="${H}" fill="#050910" />
        ${grid}
        <text x="8" y="33" fill="#64779a" font-family="monospace" font-size="10.5" font-weight="700">CLK</text>
        <polyline points="${clkPts.join(" ")}" fill="none" stroke="#38bdf8" stroke-width="1.4" opacity="0.85" />

        <text x="8" y="64" fill="#f59e0b" font-family="monospace" font-size="10.5" font-weight="700">GATE</text>
        <polyline points="${gatePts.join(" ")}" fill="none" stroke="#f59e0b" stroke-width="1.8" />

        <text x="8" y="104" fill="#22e58b" font-family="monospace" font-size="11" font-weight="700">OUT</text>
        <polyline points="${outPts.join(" ")}" fill="none" stroke="#22e58b" stroke-width="2.4" />

        <text x="${padL}" y="${H - 7}" fill="#93a4c3" font-family="monospace" font-size="10.5">${waveform.mode_name} &bull; ${scaleNote}</text>
        <text x="${W - padR}" y="${H - 7}" fill="#22e58b" font-family="monospace" font-size="10.5" text-anchor="end">${freqText}</text>
      </svg>
    `;
  }

  /**
   * Render interactive live-colored schematic for 74LS138, NAND, or OR address decoder.
   */
  function renderDecoderSchematicSVG(circuit, ev) {
    if (!circuit || !ev) return "";
    if (circuit.topology === "74ls138" && ev.ls138) {
      return render74LS138SVG(circuit, ev);
    }
    return renderGateDecoderSVG(circuit, ev);
  }

  function render74LS138SVG(circuit, ev) {
    const ls = ev.ls138;
    const W = 860;
    const H = 310;
    const csColor = ev.cs_active ? C_CS_ON : C_CS_OFF;
    const csGlow = ev.cs_active ? `filter="url(#glowGreen)"` : "";

    // Enable conditioning inputs (for G1)
    const enInputs = ls.enable_inputs || [];
    const maxShow = Math.min(enInputs.length, 8);
    let enWires = "";
    const andX = 165, andY = 30, andW = 72, andH = Math.max(54, maxShow * 14 + 12);
    for (let i = 0; i < maxShow; i++) {
      const inp = enInputs[i];
      const y = andY + 12 + i * ((andH - 20) / Math.max(1, maxShow - 1 || 1));
      const cRaw = wireColor(inp.val);
      enWires += `
        <line x1="20" y1="${y}" x2="${andX - (inp.inverted ? 14 : 0)}" y2="${y}" stroke="${cRaw}" stroke-width="2" />
        <text x="22" y="${y - 3}" fill="${cRaw}" font-family="monospace" font-size="10" font-weight="700">${inp.name}=${inp.val}</text>
      `;
      if (inp.inverted) {
        enWires += `<circle cx="${andX - 7}" cy="${y}" r="5" fill="#060a12" stroke="${cRaw}" stroke-width="2" />`;
      }
    }
    const moreLabel = enInputs.length > maxShow ? `+${enInputs.length - maxShow} more` : "";
    const g1Y = andY + andH / 2;
    const g1Col = wireColor(ls.G1);

    // 74LS138 IC Box
    const icX = 335, icY = 38, icW = 175, icH = 235;
    const g2aCol = wireColor(ls["G2A#"]);
    const g2bCol = wireColor(ls["G2B#"]);

    // Select inputs C, B, A
    const selRows = [
      { pin: "C (4)", info: ls.C, y: 192 },
      { pin: "B (2)", info: ls.B, y: 222 },
      { pin: "A (1)", info: ls.A, y: 252 },
    ];
    let selSvg = "";
    for (const s of selRows) {
      const col = wireColor(s.info.val);
      selSvg += `
        <line x1="120" y1="${s.y}" x2="${icX}" y2="${s.y}" stroke="${col}" stroke-width="2.2" />
        <text x="122" y="${s.y - 5}" fill="${col}" font-family="monospace" font-size="11" font-weight="700">${s.info.bit} = ${s.info.val}</text>
        <text x="${icX + 8}" y="${s.y + 4}" fill="#e6edf7" font-family="monospace" font-size="11">${s.pin}</text>
      `;
    }

    // Y0#..Y7# outputs
    let ySvg = "";
    const targetY = ls.target_y;
    const targetPinY = icY + 26 + targetY * 26;
    for (let y = 0; y < 8; y++) {
      const py = icY + 26 + y * 26;
      const val = ls.outputs[`Y${y}#`];
      const isTarget = y === targetY;
      const active = val === 0;
      const col = active ? C_CS_ON : "#475569";
      ySvg += `
        <text x="${icX + icW - 32}" y="${py + 4}" fill="${isTarget ? "#e6edf7" : "#64779a"}" font-family="monospace" font-size="10.5" font-weight="${isTarget ? "800" : "400"}">Y${y}#</text>
        <circle cx="${icX + icW + 6}" cy="${py}" r="4.5" fill="#060a12" stroke="${col}" stroke-width="2" />
      `;
      if (isTarget) {
        ySvg += `
          <polyline points="${icX + icW + 11},${py} 585,${py} 585,112 630,112" fill="none" stroke="${csColor}" stroke-width="3.2" ${csGlow} />
          <text x="546" y="${py - 6}" fill="${csColor}" font-family="monospace" font-size="11" font-weight="800">CS#=${ev.cs_n}</text>
        `;
      } else {
        ySvg += `<line x1="${icX + icW + 11}" y1="${py}" x2="${icX + icW + 26}" y2="${py}" stroke="${col}" stroke-width="1.5" opacity="0.65" />`;
      }
    }

    // Register select lines to peripheral chip
    const regEntries = Object.entries(ev.reg_select_values || {});
    let regSvg = "";
    regEntries.forEach(([chipPin, info], idx) => {
      const ry = 186 + idx * 32;
      const col = wireColor(info.val);
      regSvg += `
        <line x1="555" y1="${ry}" x2="630" y2="${ry}" stroke="${col}" stroke-width="2.2" />
        <text x="556" y="${ry - 5}" fill="${col}" font-family="monospace" font-size="10.5" font-weight="700">CPU ${info.cpu_pin}=${info.val}</text>
        <text x="640" y="${ry + 4}" fill="#e6edf7" font-family="monospace" font-size="11">${chipPin}</text>
      `;
    });

    const bankSrc = circuit.bus_mode === "even" ? "A0 (Even)" : (circuit.bus_mode === "odd" ? "BHE#|~A0" : "GND (8-Bit)");

    return `
      <svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;min-width:680px;">
        <defs>
          <filter id="glowGreen" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="3.5" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>
        <rect width="${W}" height="${H}" fill="#060a12" rx="6" />

        <!-- Upper Enable AND Conditioning Gate -->
        ${enWires}
        <rect x="${andX}" y="${andY}" width="${andW}" height="${andH}" rx="8" fill="#101a2e" stroke="${g1Col}" stroke-width="2" />
        <text x="${andX + andW / 2}" y="${andY + andH / 2 - 2}" fill="#e6edf7" font-family="monospace" font-size="11" font-weight="700" text-anchor="middle">AND</text>
        <text x="${andX + andW / 2}" y="${andY + andH / 2 + 12}" fill="#93a4c3" font-family="monospace" font-size="9" text-anchor="middle">${moreLabel || "Upper Bits"}</text>
        <polyline points="${andX + andW},${g1Y} 285,${g1Y} 285,78 ${icX},78" fill="none" stroke="${g1Col}" stroke-width="2.4" />

        <!-- G2A# (M/IO#) and G2B# (Bank) -->
        <line x1="20" y1="115" x2="${icX - 9}" y2="115" stroke="${g2aCol}" stroke-width="2.2" />
        <circle cx="${icX - 5}" cy="115" r="4.5" fill="#060a12" stroke="${g2aCol}" stroke-width="2" />
        <text x="24" y="109" fill="${g2aCol}" font-family="monospace" font-size="11" font-weight="700">M/IO# = ${ev.mio_n}</text>

        <line x1="20" y1="148" x2="${icX - 9}" y2="148" stroke="${g2bCol}" stroke-width="2.2" />
        <circle cx="${icX - 5}" cy="148" r="4.5" fill="#060a12" stroke="${g2bCol}" stroke-width="2" />
        <text x="24" y="142" fill="${g2bCol}" font-family="monospace" font-size="11" font-weight="700">${bankSrc} = ${ls["G2B#"]}</text>

        <!-- 74LS138 Package -->
        <rect x="${icX}" y="${icY}" width="${icW}" height="${icH}" rx="8" fill="#111d33" stroke="${ls.enabled ? C_CS_ON : "#38bdf8"}" stroke-width="2.2" />
        <text x="${icX + icW / 2}" y="${icY + 20}" fill="#38bdf8" font-family="monospace" font-size="13" font-weight="800" text-anchor="middle">74LS138</text>
        <text x="${icX + icW / 2}" y="${icY + 34}" fill="${ls.enabled ? C_CS_ON : "#f43f5e"}" font-family="monospace" font-size="10" font-weight="700" text-anchor="middle">${ls.enabled ? "ENABLED" : "DISABLED"}</text>

        <text x="${icX + 8}" y="82" fill="${g1Col}" font-family="monospace" font-size="10.5">G1=${ls.G1}</text>
        <text x="${icX + 8}" y="119" fill="${g2aCol}" font-family="monospace" font-size="10.5">G2A#=${ls["G2A#"]}</text>
        <text x="${icX + 8}" y="152" fill="${g2bCol}" font-family="monospace" font-size="10.5">G2B#=${ls["G2B#"]}</text>

        ${selSvg}
        ${ySvg}

        <!-- Peripheral Target IC -->
        <rect x="630" y="68" width="205" height="190" rx="10" fill="#101a2d" stroke="${csColor}" stroke-width="${ev.cs_active ? 3 : 2}" ${csGlow} />
        <circle cx="626" cy="112" r="5" fill="#060a12" stroke="${csColor}" stroke-width="2.2" />
        <text x="640" y="116" fill="${csColor}" font-family="monospace" font-size="11.5" font-weight="800">CS#</text>
        <text x="732" y="102" fill="#e6edf7" font-family="monospace" font-size="15" font-weight="800" text-anchor="middle">${circuit.chip}</text>
        <text x="732" y="120" fill="#93a4c3" font-family="monospace" font-size="10" text-anchor="middle">${circuit.bus_mode_info.data_bus}</text>

        <rect x="646" y="134" width="174" height="34" rx="5" fill="#070c16" stroke="${csColor}" stroke-width="1.2" />
        <text x="733" y="155" fill="${ev.cs_active ? C_CS_ON : "#94a3b8"}" font-family="monospace" font-size="11.5" font-weight="800" text-anchor="middle">${ev.selected_register}</text>

        ${regSvg}

        <!-- Legend -->
        <text x="20" y="${H - 10}" fill="#f59e0b" font-family="monospace" font-size="10">&#9632; Amber = HIGH (1)</text>
        <text x="155" y="${H - 10}" fill="#38bdf8" font-family="monospace" font-size="10">&#9632; Cyan = LOW (0)</text>
        <text x="285" y="${H - 10}" fill="#22e58b" font-family="monospace" font-size="10">&#9632; Green Glow = Active-Low CS# Selected</text>
      </svg>
    `;
  }

  function renderGateDecoderSVG(circuit, ev) {
    const gate = (ev.gates && ev.gates[0]) || { type: circuit.topology.toUpperCase(), inputs: [], output: ev.cs_n };
    const inputs = gate.inputs || [];
    const W = 860;
    const H = Math.max(290, inputs.length * 20 + 70);
    const csColor = ev.cs_active ? C_CS_ON : C_CS_OFF;
    const csGlow = ev.cs_active ? `filter="url(#glowGreen2)"` : "";

    const gateX = 330;
    const gateY = 36;
    const gateW = 140;
    const gateH = H - 76;
    const midY = gateY + gateH / 2;

    let inSvg = "";
    const showInputs = inputs.slice(0, 14);
    showInputs.forEach((inp, idx) => {
      const y = gateY + 18 + idx * ((gateH - 36) / Math.max(1, showInputs.length - 1 || 1));
      const cRaw = wireColor(inp.raw);
      const cAfter = wireColor(inp.gate_in);
      if (inp.inverted) {
        inSvg += `
          <line x1="30" y1="${y}" x2="215" y2="${y}" stroke="${cRaw}" stroke-width="2" />
          <polygon points="215,${y - 6} 215,${y + 6} 230,${y}" fill="#101a2e" stroke="${cRaw}" stroke-width="1.6" />
          <circle cx="234" cy="${y}" r="3.8" fill="#060a12" stroke="${cAfter}" stroke-width="1.8" />
          <line x1="238" y1="${y}" x2="${gateX}" y2="${y}" stroke="${cAfter}" stroke-width="2" />
        `;
      } else {
        inSvg += `<line x1="30" y1="${y}" x2="${gateX}" y2="${y}" stroke="${cRaw}" stroke-width="2" />`;
      }
      inSvg += `
        <text x="34" y="${y - 4}" fill="${cRaw}" font-family="monospace" font-size="10.5" font-weight="700">${inp.name}=${inp.raw} (req ${inp.expected})</text>
      `;
    });

    const isNand = gate.type === "NAND";
    const gateShape = isNand
      ? `<path d="M ${gateX} ${gateY} L ${gateX + 75} ${gateY} A 65 ${gateH / 2} 0 0 1 ${gateX + 75} ${gateY + gateH} L ${gateX} ${gateY + gateH} Z" fill="#111d33" stroke="${csColor}" stroke-width="2.4" />
         <circle cx="${gateX + gateW + 7}" cy="${midY}" r="7" fill="#060a12" stroke="${csColor}" stroke-width="2.4" />`
      : `<path d="M ${gateX} ${gateY} Q ${gateX + 35} ${midY} ${gateX} ${gateY + gateH} L ${gateX + 65} ${gateY + gateH} Q ${gateX + gateW} ${gateY + gateH} ${gateX + gateW} ${midY} Q ${gateX + gateW} ${gateY} ${gateX + 65} ${gateY} Z" fill="#111d33" stroke="${csColor}" stroke-width="2.4" />`;

    const outStartX = isNand ? gateX + gateW + 14 : gateX + gateW;

    const regEntries = Object.entries(ev.reg_select_values || {});
    let regSvg = "";
    regEntries.forEach(([chipPin, info], idx) => {
      const ry = midY + 42 + idx * 30;
      const col = wireColor(info.val);
      regSvg += `
        <line x1="555" y1="${ry}" x2="625" y2="${ry}" stroke="${col}" stroke-width="2.2" />
        <text x="556" y="${ry - 5}" fill="${col}" font-family="monospace" font-size="10.5" font-weight="700">CPU ${info.cpu_pin}=${info.val}</text>
        <text x="636" y="${ry + 4}" fill="#e6edf7" font-family="monospace" font-size="11">${chipPin}</text>
      `;
    });

    return `
      <svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;min-width:680px;">
        <defs>
          <filter id="glowGreen2" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="3.5" result="blur" />
            <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>
        <rect width="${W}" height="${H}" fill="#060a12" rx="6" />
        ${inSvg}
        ${gateShape}
        <text x="${gateX + 58}" y="${midY + 5}" fill="#e6edf7" font-family="monospace" font-size="14" font-weight="800" text-anchor="middle">${gate.type}</text>

        <line x1="${outStartX}" y1="${midY}" x2="620" y2="${midY}" stroke="${csColor}" stroke-width="3.2" ${csGlow} />
        <text x="${outStartX + 18}" y="${midY - 8}" fill="${csColor}" font-family="monospace" font-size="11.5" font-weight="800">CS# = ${ev.cs_n}</text>

        <rect x="625" y="${midY - 76}" width="210" height="190" rx="10" fill="#101a2d" stroke="${csColor}" stroke-width="${ev.cs_active ? 3 : 2}" ${csGlow} />
        <circle cx="621" cy="${midY}" r="5" fill="#060a12" stroke="${csColor}" stroke-width="2.2" />
        <text x="635" y="${midY + 4}" fill="${csColor}" font-family="monospace" font-size="11.5" font-weight="800">CS#</text>
        <text x="730" y="${midY - 40}" fill="#e6edf7" font-family="monospace" font-size="15" font-weight="800" text-anchor="middle">${circuit.chip}</text>
        <text x="730" y="${midY - 22}" fill="#93a4c3" font-family="monospace" font-size="10" text-anchor="middle">${circuit.bus_mode_info.data_bus}</text>

        <rect x="642" y="${midY - 12}" width="176" height="34" rx="5" fill="#070c16" stroke="${csColor}" stroke-width="1.2" />
        <text x="730" y="${midY + 9}" fill="${ev.cs_active ? C_CS_ON : "#94a3b8"}" font-family="monospace" font-size="11.5" font-weight="800" text-anchor="middle">${ev.selected_register}</text>

        ${regSvg}
      </svg>
    `;
  }

  global.StudioSVG = {
    renderPitWaveformSVG,
    renderDecoderSchematicSVG,
  };
})(window);
