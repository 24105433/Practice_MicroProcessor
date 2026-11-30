"""8086 I/O address decoding: problem generator, schematic netlist, solver and grader.

Wiring rules (see .claude/skills/x86-interfacing-spec/references/8086-address-decoding.md):
  8bit : CPU A0,A1 -> chip A0,A1, step +1
  even : D7-D0,  A0=0 enables,            CPU A1,A2 -> chip A0,A1, step +2 (even)
  odd  : D15-D8, BHE#=0 and A0=1 enables, CPU A1,A2 -> chip A0,A1, step +2 (odd)
"""
from __future__ import annotations

import random
from typing import Any

CHIP_REGISTERS = {
    "8255": ["Port A", "Port B", "Port C", "Control"],
    "8253": ["Counter 0", "Counter 1", "Counter 2", "Control"],
    "8259": ["Command (A0=0)", "Data (A0=1)"],
}
CHIP_TITLES = {"8255": "8255A PPI", "8253": "8253 PIT", "8259": "8259A PIC"}
BUSES = ("8bit", "even", "odd")
BUS_LABELS = {"8bit": "8-bit bus (8088-style)", "even": "8086 Even bank (D7-D0)", "odd": "8086 Odd bank (D15-D8)"}
DIFFICULTIES = ("beginner", "intermediate", "exam")


class DecoderError(ValueError):
    pass


def rs_lines(chip: str, bus: str) -> list[int]:
    """CPU address line wired to chip A0, A1 (in that order)."""
    n = 1 if chip == "8259" else 2
    first = 0 if bus == "8bit" else 1
    return list(range(first, first + n))


def bank_conditions(bus: str) -> dict[str, Any]:
    if bus == "even":
        return {"A0": 0, "BHE": None, "data": "D7-D0"}
    if bus == "odd":
        return {"A0": 1, "BHE": 0, "data": "D15-D8"}
    return {"A0": None, "BHE": None, "data": "D7-D0"}


def _sig(line: int) -> str:
    return f"A{line}"


# --------------------------------------------------------------------------- random spec
def random_spec(difficulty: str = "beginner", chip: str | None = None, bus: str | None = None,
                method: str | None = None, seed: int | None = None) -> dict[str, Any]:
    if difficulty not in DIFFICULTIES:
        raise DecoderError(f"difficulty must be one of {DIFFICULTIES}")
    rng = random.Random(seed)
    chip = chip or rng.choice(list(CHIP_REGISTERS))
    if difficulty == "beginner":
        bus = bus or "8bit"
        method = method or rng.choice(["138", "gates"])
        top = 7
    elif difficulty == "intermediate":
        bus = bus or rng.choice(["8bit", "even"])
        method = method or "138"
        top = 15
    else:
        bus = bus or rng.choice(["even", "odd"])
        method = method or rng.choice(["138", "gates"])
        top = 15
    if chip not in CHIP_REGISTERS or bus not in BUSES or method not in ("138", "gates"):
        raise DecoderError("invalid chip/bus/method")

    rs = rs_lines(chip, bus)
    start = rs[-1] + 1
    spec: dict[str, Any] = {"bus": bus, "method": method, "difficulty": difficulty, "seed": seed}
    lines = list(range(start, top + 1))
    if method == "138":
        offset = rng.randint(0, 2) if difficulty == "exam" else 0
        a = start + offset
        spec["cba"] = [a + 2, a + 1, a]
        spec["devices"] = [{"chip": chip, "y": rng.randint(0, 7)}]
        remaining = [l for l in lines if l not in spec["cba"]]
        skipped = [l for l in range(start, a)]  # lines between RS and CBA are not decoded
    else:
        spec["gate_style"] = rng.choice(["NAND", "OR"])
        spec["devices"] = [{"chip": chip}]
        remaining = lines
        skipped = []
    dont_care = set(skipped)
    if difficulty == "intermediate":
        upper = [l for l in remaining if l >= 12]
        dont_care |= set(rng.sample(upper, rng.randint(0, 2)))
    elif difficulty == "exam":
        cand = [l for l in remaining if l not in dont_care]
        dont_care |= set(rng.sample(cand, min(len(cand) - 2, rng.randint(2, 4))))
    spec["fixed"] = {_sig(l): rng.randint(0, 1) for l in remaining if l not in dont_care}
    return spec


# --------------------------------------------------------------------------- builder
def build_problem(spec: dict[str, Any]) -> dict[str, Any]:
    bus, method = spec["bus"], spec["method"]
    fixed = {int(k[1:]): int(v) for k, v in spec.get("fixed", {}).items()}
    devices_in = spec["devices"]
    multi = len(devices_in) > 1
    bank = bank_conditions(bus)
    cba = spec.get("cba")
    if method == "138" and (not cba or len(cba) != 3):
        raise DecoderError("74LS138 problems need three C,B,A lines")
    if method == "gates" and multi:
        raise DecoderError("gate decoding supports one device")

    devices = []
    for idx, d in enumerate(devices_in):
        chip = d["chip"]
        dbus = d.get("bus", bus)
        rs = rs_lines(chip, dbus)
        dbank = bank_conditions(dbus)
        dev_fixed: dict[int, tuple[int, str]] = {}
        for line, v in fixed.items():
            dev_fixed[line] = (v, "decoder enable" if method == "138" else "gate input")
        if method == "138":
            y = int(d["y"])
            for pos, line in enumerate(cba):
                bit = (y >> (2 - pos)) & 1
                dev_fixed[line] = (bit, f"74LS138 input {'CBA'[pos]} = {bit} selects Y{y}#")
        if dbank["A0"] is not None:
            dev_fixed[0] = (dbank["A0"], "even bank: A0=0 selects D7-D0" if dbank["A0"] == 0
                            else "odd bank: BHE#=0 and A0=1 select D15-D8")
        overlap = set(rs) & set(dev_fixed)
        if overlap:
            raise DecoderError(f"lines {overlap} cannot be both register-select and decoded")
        table = []
        for line in range(15, -1, -1):
            if line in rs:
                table.append({"line": _sig(line), "index": line, "kind": "RS",
                              "reason": f"wired to chip A{rs.index(line)} (register select)"})
            elif line in dev_fixed:
                v, why = dev_fixed[line]
                table.append({"line": _sig(line), "index": line, "kind": str(v), "reason": why})
            else:
                table.append({"line": _sig(line), "index": line, "kind": "X",
                              "reason": "not connected to the decoder (don't care)"})
        x_lines = [t["index"] for t in table if t["kind"] == "X"]
        base = sum(v << l for l, (v, _) in dev_fixed.items() if v)
        x_mask = sum(1 << l for l in x_lines)
        regs = []
        for r, name in enumerate(CHIP_REGISTERS[chip]):
            addr = base + sum(((r >> i) & 1) << line for i, line in enumerate(rs))
            regs.append({"id": f"{idx}:{r}", "name": name, "rs": f"{r:0{len(rs)}b}", "address": addr,
                         "hex": f"{addr:04X}h", "alias_last": addr | x_mask,
                         "alias_last_hex": f"{addr | x_mask:04X}h"})
        step = regs[1]["address"] - regs[0]["address"]
        devices.append({
            "index": idx, "chip": chip, "title": CHIP_TITLES[chip], "label": d.get("label", f"U{idx + 2}"),
            "bus": dbus, "bus_label": BUS_LABELS[dbus], "data": dbank["data"], "y": d.get("y"),
            "rs": [{"cpu": _sig(line), "chip": f"A{i}"} for i, line in enumerate(rs)],
            "table": table, "registers": regs, "step": step, "dont_care": [_sig(l) for l in x_lines],
            "alias_count": 2 ** len(x_lines),
            "alias_range": f"{regs[0]['address']:04X}h - {regs[-1]['alias_last']:04X}h",
        })

    schematic = _schematic(spec, fixed, devices, multi)
    for dev in devices:
        dev["steps"] = _steps(spec, dev, schematic)
    return {"spec": spec, "bus": bus, "method": method, "devices": devices, "schematic": schematic,
            "difficulty": spec.get("difficulty")}


def _schematic(spec, fixed, devices, multi) -> dict[str, Any]:
    method, bus = spec["method"], spec["bus"]
    bank = bank_conditions(bus)
    ones = [_sig(l) for l, v in sorted(fixed.items(), reverse=True) if v == 1]
    zeros = [_sig(l) for l, v in sorted(fixed.items(), reverse=True) if v == 0]
    sch: dict[str, Any] = {"method": method, "bus": bus, "devices": []}
    bank_in_enable = not multi and bank["A0"] is not None

    if method == "138":
        g1_in = list(ones)
        g2b_in = list(zeros)
        if bank_in_enable:
            if bank["A0"] == 1:
                g1_in.append("A0")
            else:
                g2b_in.append("A0")
            if bank["BHE"] == 0:
                g2b_in.append("BHE#")

        def net(inputs, kind):
            if not inputs:
                return {"kind": "vcc" if kind == "AND" else "gnd", "signal": "+5V" if kind == "AND" else "GND"}
            if len(inputs) == 1:
                return {"kind": "line", "signal": inputs[0]}
            return {"kind": "gate", "gate": {"type": kind, "inputs": [{"signal": s, "inverted": False} for s in inputs]}}

        sch["decoder"] = {
            "type": "74LS138",
            "C": _sig(spec["cba"][0]), "B": _sig(spec["cba"][1]), "A": _sig(spec["cba"][2]),
            "G1": net(g1_in, "AND"), "G2A": {"kind": "line", "signal": "M/IO#"}, "G2B": net(g2b_in, "OR"),
        }
        for dev in devices:
            cs: dict[str, Any] = {"source": f"Y{dev['y']}#"}
            dbank = bank_conditions(dev["bus"])
            if not bank_in_enable and dbank["A0"] is not None:
                inputs = [{"signal": f"Y{dev['y']}#", "inverted": False}]
                if dbank["A0"] == 0:
                    inputs.append({"signal": "A0", "inverted": False})
                else:
                    inputs.append({"signal": "A0", "inverted": True})
                    inputs.append({"signal": "BHE#", "inverted": False})
                cs = {"source": f"Y{dev['y']}#", "gate": {"type": "OR", "inputs": inputs}}
            sch["devices"].append({"chip": dev["chip"], "title": dev["title"], "label": dev["label"],
                                   "cs": cs, "rs": dev["rs"], "data": dev["data"]})
    else:
        style = spec.get("gate_style", "NAND")
        inputs = []
        # NAND: output 0 when every input is 1 -> lines needing 0 are inverted.
        # OR  : output 0 when every input is 0 -> lines needing 1 are inverted.
        need = [(s, 1) for s in ones] + [(s, 0) for s in zeros] + [("M/IO#", 0)]
        if bank["A0"] is not None:
            need.append(("A0", bank["A0"]))
        if bank["BHE"] == 0:
            need.append(("BHE#", 0))
        for s, v in need:
            inv = (v == 0) if style == "NAND" else (v == 1)
            inputs.append({"signal": s, "inverted": inv})
        sch["gate"] = {"type": style, "inputs": inputs}
        dev = devices[0]
        sch["devices"].append({"chip": dev["chip"], "title": dev["title"], "label": dev["label"],
                               "cs": {"source": "gate"}, "rs": dev["rs"], "data": dev["data"]})
    return sch


def _steps(spec, dev, sch) -> list[str]:
    s = []
    bus = dev["bus"]
    rs_desc = ", ".join(f"CPU {r['cpu']} -> chip {r['chip']}" for r in dev["rs"])
    s.append(f"1. Register select: {rs_desc}. These lines are marked RS; they change between the "
             f"{len(dev['registers'])} registers of the {dev['title']}.")
    if bus == "8bit":
        s.append("2. 8-bit bus: chip A0 is CPU A0, so consecutive registers are 1 apart (step +1).")
    elif bus == "even":
        s.append("2. Even bank: the chip sits on D7-D0 and is enabled only when A0=0, so CPU A0 cannot be a "
                 "register select. CPU A1 drives chip A0 -> registers are 2 apart (step +2), all even.")
    else:
        s.append("2. Odd bank: the chip sits on D15-D8, enabled by BHE#=0 with A0=1. CPU A1 drives chip A0 -> "
                 "registers are 2 apart (step +2), all odd.")
    if spec["method"] == "138":
        dec = sch["decoder"]
        y = dev["y"]
        s.append(f"3. The chip's CS# comes from Y{y}#. Y{y}# goes low when C B A = {y:03b}: "
                 f"{dec['C']}={y >> 2 & 1}, {dec['B']}={y >> 1 & 1}, {dec['A']}={y & 1}.")
        s.append("4. The 74LS138 is enabled only when G1=1, G2A#=0, G2B#=0. M/IO# feeds G2A#, so it must be 0 "
                 "(I/O cycle). Lines reaching G1 (directly or through an AND gate) must be 1; lines reaching G2B# "
                 "(directly or through an OR gate) must be 0.")
    else:
        g = sch["gate"]
        if g["type"] == "NAND":
            s.append("3. A NAND gate outputs 0 (CS# active) only when ALL its inputs are 1. A line that reaches it "
                     "directly must be 1; a line that passes through a NOT (bubble) must be 0. M/IO# is inverted, "
                     "so it must be 0 (I/O cycle).")
        else:
            s.append("3. An OR gate outputs 0 (CS# active) only when ALL its inputs are 0. A line that reaches it "
                     "directly must be 0; a line that passes through a NOT must be 1. M/IO# goes in directly, so it "
                     "must be 0 (I/O cycle).")
    fixed = [t for t in dev["table"] if t["kind"] in ("0", "1")]
    s.append("5. Fixed bits: " + ", ".join(f"{t['line']}={t['kind']}" for t in fixed) + ".")
    if dev["dont_care"]:
        s.append(f"6. Don't-care bits ({', '.join(dev['dont_care'])}) are not decoded. Take them as 0 for the "
                 f"primary address. Each X doubles the copies: {dev['alias_count']} aliases, foldback range "
                 f"{dev['alias_range']}.")
    else:
        s.append("6. Every address line is decoded (full decoding): no aliases.")
    regs = ", ".join(f"{r['name']} = {r['hex']}" for r in dev["registers"])
    s.append(f"7. Fill in RS = 00, 01, 10, 11 (X=0): {regs}." if len(dev["registers"]) == 4 else
             f"7. Fill in RS = 0, 1 (X=0): {regs}.")
    return s


def generate_problem(difficulty="beginner", chip=None, bus=None, method=None, seed=None) -> dict[str, Any]:
    if seed is None:
        seed = random.randrange(1, 10**9)
    return build_problem(random_spec(difficulty, chip, bus, method, seed))


# --------------------------------------------------------------------------- grading
def _norm_bit(v: Any) -> str:
    t = str(v).strip().upper()
    return {"R": "RS", "REG": "RS", "D": "X", "-": "X"}.get(t, t)


def grade(problem: dict[str, Any], bits: list[str] | None = None, addresses: dict[str, str] | None = None,
          device_index: int = 0) -> dict[str, Any]:
    from .control_words import parse_hex  # local import to avoid a cycle at module import

    result: dict[str, Any] = {"bits": None, "addresses": None}
    ok = True
    dev = problem["devices"][device_index]
    if bits is not None:
        if len(bits) != 16:
            raise DecoderError("bit map must list 16 entries A15..A0")
        wrong = []
        for given, t in zip(bits, dev["table"]):
            g = _norm_bit(given)
            if g != t["kind"]:
                wrong.append({"line": t["line"], "expected": t["kind"], "given": g or "(blank)",
                              "message": f"{t['line']} should be {t['kind']}: {t['reason']}."})
        result["bits"] = {"correct": not wrong, "wrong": wrong}
        ok &= not wrong
    if addresses is not None:
        wrong = []
        for d in problem["devices"]:
            for r in d["registers"]:
                if r["id"] not in addresses and d["index"] != device_index:
                    continue
                raw = addresses.get(r["id"], "")
                try:
                    g = parse_hex(raw)
                except (TypeError, ValueError):
                    g = None
                if g != r["address"]:
                    hint = ""
                    if g is not None:
                        diff = [f"A{b}" for b in range(15, -1, -1) if ((g ^ r["address"]) >> b) & 1]
                        hint = " Wrong bit(s): " + ", ".join(diff) + "."
                    wrong.append({"id": r["id"], "device": d["label"], "name": r["name"], "expected": r["hex"],
                                  "given": raw or "(blank)",
                                  "message": f"{d['label']} {r['name']} should be {r['hex']}.{hint}"})
        result["addresses"] = {"correct": not wrong, "wrong": wrong}
        ok &= not wrong
    result["correct"] = bool(ok)
    return result
