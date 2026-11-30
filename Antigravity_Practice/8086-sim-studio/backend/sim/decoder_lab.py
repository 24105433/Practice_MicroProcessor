"""
8086 Address Decoding & Chip-Select Lab Engine.

Supports:
- Mode A: 8-bit contiguous bus (CPU A0,A1 -> chip A0,A1; +1 step)
- Mode B: 16-bit 8086 Even Bank (D0-D7, A0=0 enables chip; CPU A1,A2 -> chip A0,A1; +2 even)
- Mode C: 16-bit 8086 Odd Bank (D8-D15, BHE#=0 & A0=1; CPU A1,A2 -> chip A0,A1; +2 odd)
- Topologies: 74LS138 3-to-8 decoder, discrete NAND gate decoder, discrete OR gate decoder
- Live wire-state evaluation for SVG schematic rendering
- Quiz puzzle generator + bit-by-bit binary/hex grader + "Walk Me Through It" solver
"""

from __future__ import annotations

import random
import re
from typing import Any


CHIP_REGISTERS: dict[str, list[str]] = {
    "8255A": ["Port A", "Port B", "Port C", "Control Reg"],
    "8253": ["Counter 0", "Counter 1", "Counter 2", "Control Word"],
    "8259A": ["A0=0 (ICW1/OCW2-3)", "A0=1 (ICW2-4/OCW1)"],
}

BUS_MODES: dict[str, dict[str, Any]] = {
    "8bit": {
        "id": "8bit",
        "label": "Mode A: 8-Bit Contiguous Bus (+1)",
        "step": 1,
        "data_bus": "D7–D0",
        "bank_rule": "No A0/BHE# bank split; CPU A0(,A1) wire directly to chip A0(,A1).",
    },
    "even": {
        "id": "even",
        "label": "Mode B: 16-Bit 8086 Even Bank (+2 Even)",
        "step": 2,
        "data_bus": "D7–D0 (Lower Bank)",
        "bank_rule": "A0 = 0 enables chip; CPU A1(,A2) wire to chip A0(,A1).",
    },
    "odd": {
        "id": "odd",
        "label": "Mode C: 16-Bit 8086 Odd Bank (+2 Odd)",
        "step": 2,
        "data_bus": "D15–D8 (Upper Bank)",
        "bank_rule": "BHE# = 0 (and A0 = 1 for byte I/O) enables chip; CPU A1(,A2) wire to chip A0(,A1).",
    },
}


def _reg_select_cpu_bits(chip: str, bus_mode: str) -> list[int]:
    """Return CPU address bit indices wired to chip internal register select pins [chip_A0] or [chip_A0, chip_A1]."""
    num_sel = 1 if chip == "8259A" else 2
    start_bit = 0 if bus_mode == "8bit" else 1
    return [start_bit + i for i in range(num_sel)]


def build_circuit_spec(
    chip: str = "8255A",
    bus_mode: str = "even",
    topology: str = "74ls138",
    fixed_bits: dict[int, int] | None = None,
    ls138_output: int = 3,
    select_bits: tuple[int, int, int] = (5, 4, 3),  # (C, B, A)
    circuit_id: str = "custom",
    title: str | None = None,
) -> dict[str, Any]:
    """
    Build a complete, self-contained decoder circuit specification.

    `fixed_bits` maps CPU address line index (0..15) -> required logic level (0 or 1)
    for upper decoded lines (excluding bank A0 and chip register select lines).
    For `74ls138`, the 3 select bits `(C, B, A)` encode `ls138_output` (0..7) automatically.
    """
    if chip not in CHIP_REGISTERS:
        raise ValueError(f"Unsupported chip: {chip}")
    if bus_mode not in BUS_MODES:
        raise ValueError(f"Unsupported bus_mode: {bus_mode}")
    if topology not in ("74ls138", "nand", "or"):
        raise ValueError(f"Unsupported topology: {topology}")

    reg_bits = _reg_select_cpu_bits(chip, bus_mode)
    # Build canonical required address constraints
    req_bits: dict[int, int] = dict(fixed_bits or {})

    # Bank enable bit constraint on A0
    if bus_mode == "even":
        req_bits[0] = 0
    elif bus_mode == "odd":
        req_bits[0] = 1

    ls138_info: dict[str, Any] | None = None
    if topology == "74ls138":
        c_bit, b_bit, a_bit = select_bits
        # Remove select bits from fixed_bits to avoid contradiction, then assign from ls138_output
        req_bits[c_bit] = (ls138_output >> 2) & 1
        req_bits[b_bit] = (ls138_output >> 1) & 1
        req_bits[a_bit] = ls138_output & 1
        # Upper fixed bits (other than C,B,A and A0) feed enable conditioning
        upper_en_bits = {k: v for k, v in req_bits.items() if k not in (c_bit, b_bit, a_bit, 0) and k not in reg_bits}
        ls138_info = {
            "select_c": c_bit,
            "select_b": b_bit,
            "select_a": a_bit,
            "target_y": ls138_output,
            "enable_bits": upper_en_bits,
        }

    # Ensure register select bits are never locked as fixed
    for rb in reg_bits:
        req_bits.pop(rb, None)

    # Build 16-bit canonical pattern (A15..A0) for base (register offset 0)
    pattern: list[str] = []
    dont_care_bits: list[int] = []
    for bit_idx in range(15, -1, -1):
        if bit_idx in reg_bits:
            chip_pin = f"A{reg_bits.index(bit_idx)}"
            pattern.append(chip_pin)
        elif bit_idx in req_bits:
            pattern.append(str(req_bits[bit_idx]))
        else:
            pattern.append("X")
            dont_care_bits.append(bit_idx)

    # Compute canonical port addresses (assuming X=0)
    base_addr = 0
    for bit_idx, val in req_bits.items():
        if val == 1:
            base_addr |= 1 << bit_idx

    step = BUS_MODES[bus_mode]["step"]
    regs = CHIP_REGISTERS[chip]
    ports: list[dict[str, Any]] = []
    for i, reg_name in enumerate(regs):
        addr = base_addr
        for sel_i, cpu_bit in enumerate(reg_bits):
            if (i >> sel_i) & 1:
                addr |= 1 << cpu_bit
        reg_pat = []
        for bit_idx in range(15, -1, -1):
            if bit_idx in reg_bits:
                sel_i = reg_bits.index(bit_idx)
                reg_pat.append(str((i >> sel_i) & 1))
            elif bit_idx in req_bits:
                reg_pat.append(str(req_bits[bit_idx]))
            else:
                reg_pat.append("X")
        ports.append({
            "index": i,
            "register": reg_name,
            "address": addr,
            "hex": f"{addr:04X}h",
            "pattern": reg_pat,
            "pattern_str": "".join(reg_pat),
        })

    # Walkthrough explanation steps
    walkthrough = _build_walkthrough(chip, bus_mode, topology, req_bits, reg_bits, dont_care_bits, ls138_info, ports)

    return {
        "id": circuit_id,
        "title": title or f"{chip} on {BUS_MODES[bus_mode]['label']} via {topology.upper()}",
        "chip": chip,
        "bus_mode": bus_mode,
        "bus_mode_info": BUS_MODES[bus_mode],
        "topology": topology,
        "req_bits": {str(k): v for k, v in sorted(req_bits.items(), reverse=True)},
        "reg_select_bits": reg_bits,
        "dont_care_bits": sorted(dont_care_bits, reverse=True),
        "ls138": ls138_info,
        "base_pattern": pattern,
        "base_address": base_addr,
        "base_address_hex": f"{base_addr:04X}h",
        "step": step,
        "ports": ports,
        "has_foldback": len(dont_care_bits) > 0,
        "mirror_count": 1 << len(dont_care_bits),
        "walkthrough": walkthrough,
    }


def _build_walkthrough(
    chip: str,
    bus_mode: str,
    topology: str,
    req_bits: dict[int, int],
    reg_bits: list[int],
    dont_care_bits: list[int],
    ls138_info: dict[str, Any] | None,
    ports: list[dict[str, Any]],
) -> list[str]:
    steps: list[str] = []
    # Step 1: Bus mode & register select pins
    pin_map = ", ".join(f"CPU A{cpu_b} -> Chip A{i}" for i, cpu_b in enumerate(reg_bits))
    if bus_mode == "8bit":
        steps.append(f"1. Bus Mode (8-Bit Contiguous): {pin_map}. Port addresses increment by +1.")
    elif bus_mode == "even":
        steps.append(f"1. Bus Mode (16-Bit Even Bank, D7–D0): A0 must be 0 to select the lower bank. {pin_map}. Addresses increment by +2 (even).")
    else:
        steps.append(f"1. Bus Mode (16-Bit Odd Bank, D15–D8): BHE# = 0 (and A0 = 1 for byte I/O) selects the upper bank. {pin_map}. Addresses increment by +2 (odd).")

    # Step 2: I/O Space qualification
    steps.append("2. I/O Space Qualification: M/IO# must be 0 (LOW) so this chip only responds to IN/OUT I/O instructions, never memory accesses.")

    # Step 3: Decoder logic
    if topology == "74ls138" and ls138_info:
        c_b, b_b, a_b = ls138_info["select_c"], ls138_info["select_b"], ls138_info["select_a"]
        ty = ls138_info["target_y"]
        en_desc = ", ".join(f"A{k}={v}" for k, v in sorted(ls138_info["enable_bits"].items(), reverse=True))
        steps.append(
            f"3. 74LS138 Enable & Select: G1=1, G2A#=0, G2B#=0 require M/IO#=0"
            + (f" and {en_desc}" if en_desc else "")
            + f". Output Y{ty}# goes LOW when (C,B,A) = (A{c_b},A{b_b},A{a_b}) = {ty:03b}b."
        )
    elif topology == "nand":
        conds = ", ".join(f"A{k}={v}" for k, v in sorted(req_bits.items(), reverse=True))
        steps.append(f"3. NAND Gate CS#: Output CS# is LOW (0) only when ALL inputs to the NAND are HIGH (1), which happens when M/IO#=0 and {conds}.")
    else:
        conds = ", ".join(f"A{k}={v}" for k, v in sorted(req_bits.items(), reverse=True))
        steps.append(f"3. OR Gate CS#: Output CS# is LOW (0) only when ALL inputs to the OR are LOW (0), which happens when M/IO#=0 and {conds}.")

    # Step 4: Don't-care bits
    if dont_care_bits:
        xs = ", ".join(f"A{b}" for b in sorted(dont_care_bits, reverse=True))
        steps.append(f"4. Don't-Care (Foldback) Lines: {xs} are unconnected -> mark as 'X' (taking X=0 gives canonical base {ports[0]['hex']}; {1 << len(dont_care_bits)} mirror images exist).")
    else:
        steps.append("4. Full 16-Bit Decoding: Every address line A15..A0 is decoded — zero mirror/foldback addresses.")

    # Step 5: Port address table
    port_summary = ", ".join(f"{p['register']}={p['hex']}" for p in ports)
    steps.append(f"5. Decoded Port Addresses (with X=0): {port_summary}.")
    return steps


def evaluate_circuit(
    circuit: dict[str, Any],
    address: int,
    bhe_n: int = 1,
    mio_n: int = 0,
) -> dict[str, Any]:
    """
    Evaluate every wire, gate, 74LS138 pin, and CS# output for a given live bus vector.
    Returns both logic truth states and an SVG netlist structure for live color rendering.
    """
    addr16 = address & 0xFFFF
    bits = {i: (addr16 >> i) & 1 for i in range(16)}
    bus_mode = circuit["bus_mode"]
    topology = circuit["topology"]
    chip = circuit["chip"]
    req_bits = {int(k): int(v) for k, v in circuit["req_bits"].items()}
    reg_bits: list[int] = circuit["reg_select_bits"]

    # Bank signal check
    if bus_mode == "even":
        bank_ok = (bits[0] == 0)
        bank_label = "A0=0 (Even)"
        bank_wire_active = 0 if bank_ok else 1  # active-low
    elif bus_mode == "odd":
        bank_ok = (bhe_n == 0 and bits[0] == 1)
        bank_label = "BHE#=0 & A0=1 (Odd)"
        bank_wire_active = 0 if bank_ok else 1
    else:
        bank_ok = True
        bank_label = "8-Bit Bus"
        bank_wire_active = 0

    mio_ok = (mio_n == 0)

    gates_eval: list[dict[str, Any]] = []
    ls138_eval: dict[str, Any] | None = None

    if topology == "74ls138" and circuit.get("ls138"):
        ls = circuit["ls138"]
        c_b, b_b, a_b = ls["select_c"], ls["select_b"], ls["select_a"]
        target_y = ls["target_y"]
        en_bits = {int(k): int(v) for k, v in ls["enable_bits"].items()}

        # Compute G1 (active HIGH): all upper address bits matching required levels -> 1
        en_matches = all(bits[k] == v for k, v in en_bits.items())
        g1 = 1 if en_matches else 0
        # G2A# (active LOW): driven by M/IO#
        g2a_n = mio_n
        # G2B# (active LOW): driven by bank select (A0 for even, BHE#|~A0 for odd, GND for 8-bit)
        g2b_n = bank_wire_active

        enabled = (g1 == 1 and g2a_n == 0 and g2b_n == 0)
        sel_val = (bits[c_b] << 2) | (bits[b_b] << 1) | bits[a_b]
        y_outputs = {}
        for y in range(8):
            y_outputs[f"Y{y}#"] = 0 if (enabled and sel_val == y) else 1

        cs_n = y_outputs[f"Y{target_y}#"]
        ls138_eval = {
            "G1": g1,
            "G2A#": g2a_n,
            "G2B#": g2b_n,
            "enabled": enabled,
            "C": {"bit": f"A{c_b}", "val": bits[c_b]},
            "B": {"bit": f"A{b_b}", "val": bits[b_b]},
            "A": {"bit": f"A{a_b}", "val": bits[a_b]},
            "selected_index": sel_val,
            "target_y": target_y,
            "outputs": y_outputs,
            "enable_inputs": [
                {"name": f"A{k}", "val": bits[k], "expected": v, "inverted": (v == 0), "after_inv": 1 if bits[k] == v else 0}
                for k, v in sorted(en_bits.items(), reverse=True)
            ],
        }
    elif topology == "nand":
        # Every required bit enters NAND as HIGH when matched (NOT gate on 0-expected bits)
        nand_inputs = []
        for k, v in sorted(req_bits.items(), reverse=True):
            if k == 0 and bus_mode == "odd":
                continue  # handled with BHE# below
            after = (1 - bits[k]) if v == 0 else bits[k]
            nand_inputs.append({"name": f"A{k}", "raw": bits[k], "expected": v, "inverted": (v == 0), "gate_in": after})
        nand_inputs.append({"name": "M/IO#", "raw": mio_n, "expected": 0, "inverted": True, "gate_in": 1 - mio_n})
        if bus_mode == "odd":
            nand_inputs.append({"name": "BHE#", "raw": bhe_n, "expected": 0, "inverted": True, "gate_in": 1 - bhe_n})
            nand_inputs.append({"name": "A0", "raw": bits[0], "expected": 1, "inverted": False, "gate_in": bits[0]})
        all_high = all(inp["gate_in"] == 1 for inp in nand_inputs)
        cs_n = 0 if all_high else 1
        gates_eval.append({"type": "NAND", "inputs": nand_inputs, "output": cs_n})
    else:  # "or"
        # Every required bit enters OR as LOW when matched (NOT gate on 1-expected bits)
        or_inputs = []
        for k, v in sorted(req_bits.items(), reverse=True):
            if k == 0 and bus_mode == "odd":
                continue
            after = (1 - bits[k]) if v == 1 else bits[k]
            or_inputs.append({"name": f"A{k}", "raw": bits[k], "expected": v, "inverted": (v == 1), "gate_in": after})
        or_inputs.append({"name": "M/IO#", "raw": mio_n, "expected": 0, "inverted": False, "gate_in": mio_n})
        if bus_mode == "odd":
            or_inputs.append({"name": "BHE#", "raw": bhe_n, "expected": 0, "inverted": False, "gate_in": bhe_n})
            or_inputs.append({"name": "A0", "raw": bits[0], "expected": 1, "inverted": True, "gate_in": 1 - bits[0]})
        all_low = all(inp["gate_in"] == 0 for inp in or_inputs)
        cs_n = 0 if all_low else 1
        gates_eval.append({"type": "OR", "inputs": or_inputs, "output": cs_n})

    cs_active = (cs_n == 0)
    reg_idx = 0
    for sel_i, cpu_bit in enumerate(reg_bits):
        if bits[cpu_bit]:
            reg_idx |= 1 << sel_i
    selected_register = CHIP_REGISTERS[chip][reg_idx] if cs_active else "CHIP DESELECTED (High-Z)"

    # Explain why CS# is inactive if it is
    reasons = []
    if not mio_ok:
        reasons.append("M/IO#=1 (Memory cycle, not I/O cycle)")
    if not bank_ok:
        reasons.append(f"Bank select mismatch ({bank_label})")
    for k, v in sorted(req_bits.items(), reverse=True):
        if bits[k] != v:
            reasons.append(f"A{k}={bits[k]} (needs {v})")

    return {
        "address": addr16,
        "address_hex": f"{addr16:04X}h",
        "address_bin": f"{addr16:016b}",
        "bits": [bits[i] for i in range(15, -1, -1)],
        "bhe_n": bhe_n,
        "mio_n": mio_n,
        "bank_ok": bank_ok,
        "bank_label": bank_label,
        "mio_ok": mio_ok,
        "cs_n": cs_n,
        "cs_active": cs_active,
        "chip": chip,
        "reg_select_values": {f"Chip A{i}": {"cpu_pin": f"A{b}", "val": bits[b]} for i, b in enumerate(reg_bits)},
        "selected_register": selected_register,
        "selected_register_index": reg_idx if cs_active else None,
        "ls138": ls138_eval,
        "gates": gates_eval,
        "inactive_reasons": [] if cs_active else reasons,
    }


def get_explorer_presets() -> list[dict[str, Any]]:
    """Curated interactive circuits covering 74LS138, NAND, OR across 8-bit, Even, and Odd banks."""
    return [
        build_circuit_spec(
            chip="8255A",
            bus_mode="even",
            topology="74ls138",
            fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 1, 8: 1, 7: 0, 6: 0},
            ls138_output=0,
            select_bits=(5, 4, 3),
            circuit_id="preset_even_138_8255",
            title="8255A Even Bank (0300h–0306h) via 74LS138 Y0#",
        ),
        build_circuit_spec(
            chip="8253",
            bus_mode="odd",
            topology="74ls138",
            fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 1, 8: 1, 7: 0, 6: 0},
            ls138_output=2,
            select_bits=(5, 4, 3),
            circuit_id="preset_odd_138_8253",
            title="8253 Odd Bank (0311h–0317h) via 74LS138 Y2#",
        ),
        build_circuit_spec(
            chip="8259A",
            bus_mode="even",
            topology="nand",
            fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 0, 8: 0, 7: 0, 6: 0, 5: 1, 4: 0, 3: 0, 2: 0},
            circuit_id="preset_even_nand_8259",
            title="8259A Even Bank (0020h, 0022h) via NAND Gate",
        ),
        build_circuit_spec(
            chip="8255A",
            bus_mode="8bit",
            topology="or",
            fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 1, 8: 0, 7: 0, 6: 1, 5: 0, 4: 0, 3: 0, 2: 0},
            circuit_id="preset_8bit_or_8255",
            title="8255A 8-Bit Contiguous (0240h–0243h) via OR Gate",
        ),
        build_circuit_spec(
            chip="8255A",
            bus_mode="even",
            topology="74ls138",
            fixed_bits={9: 1, 8: 0, 7: 1, 6: 0},  # Partial decoding -> A15..A10 are Don't Care (X)!
            ls138_output=5,
            select_bits=(5, 4, 3),
            circuit_id="preset_partial_foldback",
            title="Partial Decoding with Foldback (X bits on A15–A10)",
        ),
    ]


def generate_puzzle(
    bus_mode: str | None = None,
    topology: str | None = None,
    chip: str | None = None,
    allow_partial: bool = False,
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate a random Address Decoding & Chip-Select quiz puzzle."""
    rng = random.Random(seed)
    chosen_mode = bus_mode if bus_mode in BUS_MODES else rng.choice(["8bit", "even", "odd"])
    chosen_topo = topology if topology in ("74ls138", "nand", "or") else rng.choice(["74ls138", "nand", "or"])
    chosen_chip = chip if chip in CHIP_REGISTERS else rng.choice(["8255A", "8253", "8259A"])

    reg_bits = _reg_select_cpu_bits(chosen_chip, chosen_mode)
    min_upper = max(reg_bits) + 1

    # Pick realistic upper address bits (A15..A10 typically 0, A9..min_upper randomized)
    fixed_bits: dict[int, int] = {}
    if allow_partial:
        # Leave A15..A12 as don't-care (X)
        upper_top = 11
    else:
        upper_top = 15

    ls138_y = rng.randint(0, 7)
    select_bits = (min_upper + 2, min_upper + 1, min_upper)

    for b in range(upper_top, min_upper - 1, -1):
        if chosen_topo == "74ls138" and b in select_bits:
            continue
        if b >= 12:
            fixed_bits[b] = 0
        else:
            fixed_bits[b] = rng.randint(0, 1)

    pid = f"quiz_{chosen_chip}_{chosen_mode}_{chosen_topo}_{rng.randint(1000, 9999)}"
    circuit = build_circuit_spec(
        chip=chosen_chip,
        bus_mode=chosen_mode,
        topology=chosen_topo,
        fixed_bits=fixed_bits,
        ls138_output=ls138_y,
        select_bits=select_bits,
        circuit_id=pid,
    )
    # Include an initial evaluation at base address for SVG rendering
    init_eval = evaluate_circuit(
        circuit,
        address=circuit["base_address"],
        bhe_n=0 if chosen_mode == "odd" else 1,
        mio_n=0,
    )
    circuit["reference_eval"] = init_eval
    return circuit


def _normalize_hex_port(text: str) -> int | None:
    s = text.strip().upper().replace("0X", "").rstrip("H").strip()
    if not s or not re.fullmatch(r"[0-9A-F]{1,4}", s):
        return None
    return int(s, 16)


def grade_puzzle(circuit: dict[str, Any], submitted_bits: list[str], submitted_ports: list[str]) -> dict[str, Any]:
    """
    Grade a student's 16-bit decoding matrix (`A15..A0`, each '0', '1', or 'X')
    and hex port addresses for each chip register.
    """
    expected_base_pat: list[str] = circuit["base_pattern"]
    reg_bits: set[int] = set(circuit["reg_select_bits"])
    bit_results: list[dict[str, Any]] = []
    wrong_bits: list[str] = []

    for idx in range(16):
        bit_num = 15 - idx
        exp_raw = expected_base_pat[idx]
        # For register select lines (A0/A1 on chip), accept 'X', '0', 'A0', 'A1' cleanly
        sub = (submitted_bits[idx] if idx < len(submitted_bits) else "").strip().upper()
        if bit_num in reg_bits:
            ok = sub in ("X", "0", "1", exp_raw, "R", "S")
            exp_display = exp_raw
        else:
            ok = (sub == exp_raw)
            exp_display = exp_raw
        if not ok:
            wrong_bits.append(f"A{bit_num}")
        bit_results.append({
            "bit": f"A{bit_num}",
            "bit_num": bit_num,
            "expected": exp_display,
            "submitted": sub or "?",
            "correct": ok,
        })

    expected_ports: list[dict[str, Any]] = circuit["ports"]
    port_results: list[dict[str, Any]] = []
    wrong_ports = 0
    for i, ep in enumerate(expected_ports):
        sub_raw = submitted_ports[i] if i < len(submitted_ports) else ""
        sub_val = _normalize_hex_port(sub_raw)
        ok = (sub_val == ep["address"])
        if not ok:
            wrong_ports += 1
        port_results.append({
            "register": ep["register"],
            "expected_hex": ep["hex"],
            "submitted": sub_raw.strip() or "(empty)",
            "correct": ok,
        })

    bits_correct = sum(1 for r in bit_results if r["correct"])
    ports_correct = sum(1 for r in port_results if r["correct"])
    total_checks = 16 + len(expected_ports)
    total_correct = bits_correct + ports_correct
    score_pct = round((total_correct / total_checks) * 100, 1)
    passed = (len(wrong_bits) == 0 and wrong_ports == 0)

    return {
        "passed": passed,
        "score_pct": score_pct,
        "bits_correct": bits_correct,
        "ports_correct": ports_correct,
        "total_ports": len(expected_ports),
        "wrong_bits": wrong_bits,
        "bit_results": bit_results,
        "port_results": port_results,
        "walkthrough": circuit["walkthrough"],
    }
