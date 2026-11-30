"""
Command Byte Workbench, Timing/Count Calculator, 8259 ICW Wizard, and Speed Drills.

Strictly aligned with Intel 8255A, 8253, and 8259A datasheets.
"""

from __future__ import annotations

import math
import random
import re
from typing import Any

from backend.sim.peripherals import byte_to_bits, decode_bcd_16, generate_8253_waveform


# =====================================================================
# 1. LIVE COMMAND-BYTE DECODERS (D7..D0 SWITCHBOARDS)
# =====================================================================

def decode_8255_control(byte_val: int) -> dict[str, Any]:
    val = byte_val & 0xFF
    bits = byte_to_bits(val)
    if val & 0x80:
        ga_raw = (val >> 5) & 0x03
        ga_mode = 2 if ga_raw >= 2 else ga_raw
        pa_dir = "INPUT" if (val & 0x10) else "OUTPUT"
        pcu_dir = "INPUT" if (val & 0x08) else "OUTPUT"
        gb_mode = 1 if (val & 0x04) else 0
        pb_dir = "INPUT" if (val & 0x02) else "OUTPUT"
        pcl_dir = "INPUT" if (val & 0x01) else "OUTPUT"
        fields = [
            {"bits": "D7", "val": "1", "meaning": "Mode Set Active"},
            {"bits": "D6–D5", "val": f"{ga_raw:02b}", "meaning": f"Group A Mode {ga_mode}"},
            {"bits": "D4", "val": str((val >> 4) & 1), "meaning": f"Port A = {pa_dir}"},
            {"bits": "D3", "val": str((val >> 3) & 1), "meaning": f"Port C Upper (PC7–PC4) = {pcu_dir}"},
            {"bits": "D2", "val": str((val >> 2) & 1), "meaning": f"Group B Mode {gb_mode}"},
            {"bits": "D1", "val": str((val >> 1) & 1), "meaning": f"Port B = {pb_dir}"},
            {"bits": "D0", "val": str(val & 1), "meaning": f"Port C Lower (PC3–PC0) = {pcl_dir}"},
        ]
        summary = (
            f"Mode Set ({val:02X}h): GrpA M{ga_mode} [PA={pa_dir}, PCU={pcu_dir}] | "
            f"GrpB M{gb_mode} [PB={pb_dir}, PCL={pcl_dir}]"
        )
        return {
            "chip": "8255A",
            "kind": "MODE_SET",
            "byte": val,
            "hex": f"{val:02X}h",
            "binary": f"{val:08b}",
            "bits": bits,
            "fields": fields,
            "summary": summary,
            "decoded": {
                "group_a_mode": ga_mode,
                "group_b_mode": gb_mode,
                "port_a": pa_dir,
                "port_b": pb_dir,
                "port_c_upper": pcu_dir,
                "port_c_lower": pcl_dir,
            },
        }
    else:
        bit_sel = (val >> 1) & 0x07
        action = "SET (1)" if (val & 0x01) else "RESET (0)"
        dc = (val >> 4) & 0x07
        fields = [
            {"bits": "D7", "val": "0", "meaning": "BSR Mode (Port C Single-Bit Set/Reset)"},
            {"bits": "D6–D4", "val": f"{dc:03b}", "meaning": "Don't Care (canonical 000)"},
            {"bits": "D3–D1", "val": f"{bit_sel:03b}", "meaning": f"Select Port C bit PC{bit_sel}"},
            {"bits": "D0", "val": str(val & 1), "meaning": f"Action = {action}"},
        ]
        summary = f"BSR ({val:02X}h): {action} bit PC{bit_sel} without disturbing other Port C bits"
        return {
            "chip": "8255A",
            "kind": "BSR",
            "byte": val,
            "hex": f"{val:02X}h",
            "binary": f"{val:08b}",
            "bits": bits,
            "fields": fields,
            "summary": summary,
            "warnings": ["D6–D4 are non-zero (canonical BSR uses 000)"] if dc != 0 else [],
            "decoded": {"pc_bit": bit_sel, "set": bool(val & 0x01), "action": action},
        }


def decode_8253_control(
    byte_val: int,
    clock_hz: float = 1_000_000.0,
    reload_raw: int = 1000,
) -> dict[str, Any]:
    val = byte_val & 0xFF
    bits = byte_to_bits(val)
    sc = (val >> 6) & 0x03
    rl = (val >> 4) & 0x03
    m_raw = (val >> 1) & 0x07
    bcd = bool(val & 0x01)

    warnings: list[str] = []
    if sc == 3:
        sc_text = "INVALID on 8253 (11 = Read-Back on 8254 only)"
        warnings.append(sc_text)
    else:
        sc_text = f"Counter {sc}"

    rl_map = {
        0: "Counter Latch Command",
        1: "Read/Load LSB Only",
        2: "Read/Load MSB Only",
        3: "Read/Load LSB first, then MSB",
    }
    mode_eff = 2 if m_raw == 6 else (3 if m_raw == 7 else m_raw)
    mode_names = {
        0: "Mode 0 (Interrupt on Terminal Count)",
        1: "Mode 1 (Hardware One-Shot)",
        2: "Mode 2 (Rate Generator)",
        3: "Mode 3 (Square Wave Generator)",
        4: "Mode 4 (Software Triggered Strobe)",
        5: "Mode 5 (Hardware Triggered Strobe)",
    }

    raw16 = reload_raw & 0xFFFF
    if bcd:
        eff_count, bcd_valid = decode_bcd_16(raw16)
        if not bcd_valid:
            warnings.append(f"Reload {raw16:04X}h has non-BCD hex digit (>9)!")
    else:
        eff_count = 65536 if raw16 == 0 else raw16
        bcd_valid = True

    f_out = clock_hz / eff_count if eff_count > 0 else 0.0
    period_ms = (eff_count / clock_hz) * 1000.0 if clock_hz > 0 else 0.0
    waveform = generate_8253_waveform(mode_eff, eff_count)

    fields = [
        {"bits": "D7–D6", "val": f"{sc:02b}", "meaning": f"SC: {sc_text}"},
        {"bits": "D5–D4", "val": f"{rl:02b}", "meaning": f"RL: {rl_map[rl]}"},
        {"bits": "D3–D1", "val": f"{m_raw:03b}", "meaning": mode_names[mode_eff]},
        {"bits": "D0", "val": str(int(bcd)), "meaning": "4-Decade BCD (0000h=10000)" if bcd else "16-Bit Binary (0000h=65536)"},
    ]
    summary = (
        f"8253 CW ({val:02X}h): {sc_text}, {rl_map[rl]}, {mode_names[mode_eff]}, "
        f"{'BCD' if bcd else 'Binary'}"
    )
    return {
        "chip": "8253",
        "byte": val,
        "hex": f"{val:02X}h",
        "binary": f"{val:08b}",
        "bits": bits,
        "valid": sc != 3 and bcd_valid,
        "warnings": warnings,
        "fields": fields,
        "summary": summary,
        "decoded": {
            "counter": sc if sc < 3 else None,
            "rl_mode": rl,
            "rl_label": rl_map[rl],
            "mode": mode_eff,
            "bcd": bcd,
        },
        "timing": {
            "clock_hz": clock_hz,
            "reload_raw": raw16,
            "reload_hex": f"{raw16:04X}h",
            "lsb_hex": f"{raw16 & 0xFF:02X}h",
            "msb_hex": f"{(raw16 >> 8) & 0xFF:02X}h",
            "effective_count": eff_count,
            "output_freq_hz": round(f_out, 4),
            "period_ms": round(period_ms, 6),
        },
        "waveform": waveform,
    }


def calculate_8253_count(
    clock_hz: float,
    target_freq_hz: float | None = None,
    target_delay_ms: float | None = None,
    bcd: bool = False,
) -> dict[str, Any]:
    """Calculate 8253 counter reload N = f_in / f_out = delay * f_in with BCD/Binary & cascade guidance."""
    if clock_hz <= 0:
        raise ValueError("clock_hz must be positive")
    if target_freq_hz is not None and target_freq_hz > 0:
        n_float = clock_hz / target_freq_hz
        formula = f"N = f_in / f_out = {clock_hz:g} / {target_freq_hz:g}"
    elif target_delay_ms is not None and target_delay_ms > 0:
        n_float = (target_delay_ms / 1000.0) * clock_hz
        formula = f"N = delay * f_in = ({target_delay_ms:g} ms) * {clock_hz:g} Hz"
    else:
        raise ValueError("Provide positive target_freq_hz or target_delay_ms")

    n_int = max(1, int(round(n_float)))
    max_single = 10000 if bcd else 65536
    needs_cascade = n_int > max_single

    cascade_pair: dict[str, int] | None = None
    if needs_cascade:
        # Find balanced factor pair (n1, n2) <= max_single
        best_n1, best_n2 = max_single, max(1, int(round(n_int / max_single)))
        limit = min(max_single, int(math.isqrt(n_int)) + 1)
        for d in range(limit, 1, -1):
            if n_int % d == 0 and (n_int // d) <= max_single:
                best_n1, best_n2 = d, n_int // d
                break
        cascade_pair = {"counter_a": best_n1, "counter_b": best_n2, "product": best_n1 * best_n2}

    if not needs_cascade:
        if bcd:
            raw_hex_val = 0 if n_int == 10000 else int(f"{n_int:04d}", 16)
        else:
            raw_hex_val = 0 if n_int == 65536 else n_int
    else:
        raw_hex_val = 0

    actual_freq = clock_hz / n_int
    actual_delay_ms = (n_int / clock_hz) * 1000.0

    return {
        "formula": formula,
        "clock_hz": clock_hz,
        "exact_n": round(n_float, 4),
        "count_n": n_int,
        "bcd": bcd,
        "max_single_count": max_single,
        "needs_cascade": needs_cascade,
        "cascade_suggestion": cascade_pair,
        "reload_hex": f"{raw_hex_val:04X}h" if not needs_cascade else "CASCADE",
        "lsb_hex": f"{raw_hex_val & 0xFF:02X}h" if not needs_cascade else "--",
        "msb_hex": f"{(raw_hex_val >> 8) & 0xFF:02X}h" if not needs_cascade else "--",
        "actual_freq_hz": round(actual_freq, 4),
        "actual_delay_ms": round(actual_delay_ms, 6),
    }


def decode_8259_words(
    icw1: int = 0x13,
    icw2: int = 0x20,
    icw3: int = 0x04,
    icw4: int = 0x01,
    ocw1: int = 0x00,
    ocw2: int = 0x20,
    is_master: bool = True,
) -> dict[str, Any]:
    """Decode full 8259A ICW1-ICW4 + OCW1/OCW2 configuration and build the live IVT table."""
    w1, w2, w3, w4 = icw1 & 0xFF, icw2 & 0xFF, icw3 & 0xFF, icw4 & 0xFF
    o1, o2 = ocw1 & 0xFF, ocw2 & 0xFF

    warnings: list[str] = []
    if not (w1 & 0x10):
        warnings.append("ICW1 D4 MUST be 1 (otherwise the 8259A interprets it as OCW2/OCW3)!")
    if w2 & 0x07:
        warnings.append(f"ICW2 lower 3 bits ({w2 & 0x07:03b}b) are ignored in 8086 mode; base vector snaps to {w2 & 0xF8:02X}h.")

    ltim = bool(w1 & 0x08)
    sngl = bool(w1 & 0x02)
    ic4 = bool(w1 & 0x01)
    vec_base = w2 & 0xF8

    sfnm = bool(w4 & 0x10)
    buf_bits = (w4 >> 2) & 0x03
    buf_label = {0: "Non-Buffered", 1: "Non-Buffered", 2: "Buffered Slave", 3: "Buffered Master"}[buf_bits]
    aeoi = bool(w4 & 0x02)
    upm_8086 = bool(w4 & 0x01)
    if ic4 and not upm_8086:
        warnings.append("ICW4 D0 (uPM) = 0 selects 8085 mode! Set D0 = 1 for Intel 8086/8088.")

    checklist = [
        {"step": "ICW1", "port": "A0 = 0", "hex": f"{w1:02X}h", "required": True,
         "detail": f"D4=1, {'Level' if ltim else 'Edge'}-triggered, {'Single' if sngl else 'Cascade'}, {'ICW4 needed' if ic4 else 'No ICW4'}"},
        {"step": "ICW2", "port": "A0 = 1", "hex": f"{w2:02X}h", "required": True,
         "detail": f"Vector Base = {vec_base:02X}h (IR0..IR7 -> {vec_base:02X}h..{vec_base + 7:02X}h)"},
        {"step": "ICW3", "port": "A0 = 1", "hex": f"{w3:02X}h", "required": not sngl,
         "detail": ("Skipped (SNGL=1 Single mode)" if sngl else
                    (f"Master slave-bitmask {w3:08b}b (slaves on {[f'IR{i}' for i in range(8) if w3 & (1<<i)] or ['none']})"
                     if is_master else f"Slave ID = IR{w3 & 0x07}"))},
        {"step": "ICW4", "port": "A0 = 1", "hex": f"{w4:02X}h", "required": ic4,
         "detail": ("Skipped (IC4=0)" if not ic4 else
                    f"{'8086' if upm_8086 else '8085'} mode, {'AEOI' if aeoi else 'Normal EOI'}, {buf_label}, SFNM={'On' if sfnm else 'Off'}")},
        {"step": "OCW1", "port": "A0 = 1", "hex": f"{o1:02X}h", "required": False,
         "detail": f"IMR = {o1:08b}b (Enabled: {[f'IR{i}' for i in range(8) if not (o1 & (1<<i))] or ['none']})"},
        {"step": "OCW2", "port": "A0 = 0", "hex": f"{o2:02X}h", "required": False,
         "detail": ("Non-Specific EOI (20h)" if o2 == 0x20 else
                    (f"Specific EOI for IR{o2 & 7} ({o2:02X}h)" if (o2 & 0xF8) == 0x60 else f"OCW2 {o2:02X}h"))},
    ]

    ivt = []
    for ir in range(8):
        v = (vec_base + ir) & 0xFF
        off = v * 4
        ivt.append({
            "ir": f"IR{ir}",
            "vector_type": v,
            "vector_hex": f"{v:02X}h",
            "ivt_offset_hex": f"{off:04X}h",
            "ivt_address": f"0000:{off:04X}h",
            "enabled": not bool(o1 & (1 << ir)),
        })

    return {
        "chip": "8259A",
        "warnings": warnings,
        "icw1": {"byte": w1, "hex": f"{w1:02X}h", "bits": byte_to_bits(w1)},
        "icw2": {"byte": w2, "hex": f"{w2:02X}h", "bits": byte_to_bits(w2), "vector_base_hex": f"{vec_base:02X}h"},
        "icw3": {"byte": w3, "hex": f"{w3:02X}h", "bits": byte_to_bits(w3), "required": not sngl},
        "icw4": {"byte": w4, "hex": f"{w4:02X}h", "bits": byte_to_bits(w4), "required": ic4},
        "ocw1": {"byte": o1, "hex": f"{o1:02X}h", "bits": byte_to_bits(o1)},
        "ocw2": {"byte": o2, "hex": f"{o2:02X}h", "bits": byte_to_bits(o2)},
        "checklist": checklist,
        "ivt": ivt,
    }


# =====================================================================
# 2. ENCODE / DECODE SPEED DRILLS + EXACT BIT-DIFF GRADER
# =====================================================================

def _parse_byte_answer(ans: str) -> int | None:
    s = ans.strip().upper().replace("_", "").replace(" ", "")
    if not s:
        return None
    if s.startswith("0X"):
        s_hex = s[2:]
        return int(s_hex, 16) if re.fullmatch(r"[0-9A-F]{1,2}", s_hex) else None
    if s.endswith("H") and re.fullmatch(r"[0-9A-F]{1,3}H", s):
        val = int(s[:-1], 16)
        return val if 0 <= val <= 0xFF else None
    if s.startswith("0B") and re.fullmatch(r"0B[01]{1,8}", s):
        return int(s[2:], 2)
    if s.endswith("B") and re.fullmatch(r"[01]{1,8}B", s):
        return int(s[:-1], 2)
    if re.fullmatch(r"[01]{8}", s):
        return int(s, 2)
    if re.fullmatch(r"[0-9A-F]{1,2}", s):
        return int(s, 16)
    return None


def generate_drill(chip: str | None = None, direction: str | None = None, seed: int | None = None) -> dict[str, Any]:
    """Generate an Encode or Decode drill for 8255A, 8253, or 8259A."""
    rng = random.Random(seed)
    c = chip if chip in ("8255", "8253", "8259") else rng.choice(["8255", "8253", "8259"])
    d = direction if direction in ("encode", "decode") else rng.choice(["encode", "decode"])

    if c == "8255":
        if rng.random() < 0.35:
            # BSR command
            pc_bit = rng.randint(0, 7)
            set_flag = rng.randint(0, 1)
            expected = (pc_bit << 1) | set_flag
            act = "SET (1)" if set_flag else "RESET (0)"
            if d == "encode":
                return {
                    "id": f"drill_8255_bsr_{rng.randint(1000,9999)}",
                    "chip": "8255",
                    "topic": "8255_bsr",
                    "direction": "encode",
                    "prompt": f"Encode the 8255A BSR control byte to {act} bit PC{pc_bit} (use 000 for D6–D4).",
                    "expected_byte": expected,
                    "expected_hex": f"{expected:02X}h",
                    "expected_bin": f"{expected:08b}",
                    "bit_labels": ["D7(BSR=0)", "D6(0)", "D5(0)", "D4(0)", "D3(B2)", "D2(B1)", "D1(B0)", "D0(S/R)"],
                    "explanation": decode_8255_control(expected)["summary"],
                }
            else:
                return {
                    "id": f"drill_8255_bsr_dec_{rng.randint(1000,9999)}",
                    "chip": "8255",
                    "topic": "8255_bsr",
                    "direction": "decode",
                    "prompt": f"Decode 8255A Control Word {expected:02X}h ({expected:08b}b): Which Port C bit and action (e.g. 'SET PC5' or 'RESET PC2')?",
                    "given_byte": expected,
                    "choices": [
                        f"SET PC{pc_bit}",
                        f"RESET PC{pc_bit}",
                        f"SET PC{(pc_bit + 1) % 8}",
                        f"Mode 0 Port C Output",
                    ],
                    "expected_choice": f"{'SET' if set_flag else 'RESET'} PC{pc_bit}",
                    "expected_byte": expected,
                    "explanation": decode_8255_control(expected)["summary"],
                }
        else:
            # Mode Set
            ga = rng.choice([0, 0, 1])
            gb = rng.choice([0, 0, 1])
            pa_in = rng.randint(0, 1)
            pcu_in = rng.randint(0, 1)
            pb_in = rng.randint(0, 1)
            pcl_in = rng.randint(0, 1)
            expected = 0x80 | (ga << 5) | (pa_in << 4) | (pcu_in << 3) | (gb << 2) | (pb_in << 1) | pcl_in
            desc = (
                f"Group A Mode {ga}, Port A={'Input' if pa_in else 'Output'}, "
                f"PC Upper={'Input' if pcu_in else 'Output'}, Group B Mode {gb}, "
                f"Port B={'Input' if pb_in else 'Output'}, PC Lower={'Input' if pcl_in else 'Output'}"
            )
            if d == "encode":
                return {
                    "id": f"drill_8255_mode_{rng.randint(1000,9999)}",
                    "chip": "8255",
                    "topic": "8255_mode_set",
                    "direction": "encode",
                    "prompt": f"Encode the 8255A Mode Set control byte for: {desc}.",
                    "expected_byte": expected,
                    "expected_hex": f"{expected:02X}h",
                    "expected_bin": f"{expected:08b}",
                    "bit_labels": ["D7(1)", "D6(GA1)", "D5(GA0)", "D4(PA)", "D3(PCU)", "D2(GB)", "D1(PB)", "D0(PCL)"],
                    "explanation": decode_8255_control(expected)["summary"],
                }
            else:
                wrong1 = f"Group A Mode {ga}, Port A={'Output' if pa_in else 'Input'}, PC Upper={'Input' if pcu_in else 'Output'}, Group B Mode {gb}, Port B={'Input' if pb_in else 'Output'}, PC Lower={'Input' if pcl_in else 'Output'}"
                wrong2 = f"Group A Mode {ga}, Port A={'Input' if pa_in else 'Output'}, PC Upper={'Output' if pcu_in else 'Input'}, Group B Mode {gb}, Port B={'Output' if pb_in else 'Input'}, PC Lower={'Input' if pcl_in else 'Output'}"
                wrong3 = f"BSR Mode: Set bit PC{(expected >> 1) & 7}"
                choices = [desc, wrong1, wrong2, wrong3]
                rng.shuffle(choices)
                return {
                    "id": f"drill_8255_mode_dec_{rng.randint(1000,9999)}",
                    "chip": "8255",
                    "topic": "8255_mode_set",
                    "direction": "decode",
                    "prompt": f"Decode 8255A Control Word {expected:02X}h ({expected:08b}b):",
                    "given_byte": expected,
                    "choices": choices,
                    "expected_choice": desc,
                    "expected_byte": expected,
                    "explanation": decode_8255_control(expected)["summary"],
                }

    elif c == "8253":
        sc = rng.randint(0, 2)
        rl = rng.choice([1, 2, 3, 3])
        mode = rng.choice([0, 1, 2, 3, 4, 5])
        bcd = rng.choice([0, 0, 1])
        expected = (sc << 6) | (rl << 4) | (mode << 1) | bcd
        rl_txt = {1: "LSB only", 2: "MSB only", 3: "LSB then MSB"}[rl]
        mode_txt = {
            0: "Mode 0 (Interrupt on Terminal Count)",
            1: "Mode 1 (One-Shot)",
            2: "Mode 2 (Rate Generator)",
            3: "Mode 3 (Square Wave)",
            4: "Mode 4 (SW Strobe)",
            5: "Mode 5 (HW Strobe)",
        }[mode]
        desc = f"Counter {sc}, {rl_txt}, {mode_txt}, {'BCD' if bcd else 'Binary'}"
        if d == "encode":
            return {
                "id": f"drill_8253_enc_{rng.randint(1000,9999)}",
                "chip": "8253",
                "topic": "8253_control",
                "direction": "encode",
                "prompt": f"Encode the 8253 PIT control word for: {desc}.",
                "expected_byte": expected,
                "expected_hex": f"{expected:02X}h",
                "expected_bin": f"{expected:08b}",
                "bit_labels": ["D7(SC1)", "D6(SC0)", "D5(RL1)", "D4(RL0)", "D3(M2)", "D2(M1)", "D1(M0)", "D0(BCD)"],
                "explanation": decode_8253_control(expected)["summary"],
            }
        else:
            alt_mode = (mode + 1) % 6
            w1 = f"Counter {(sc + 1) % 3}, {rl_txt}, {mode_txt}, {'BCD' if bcd else 'Binary'}"
            w2 = f"Counter {sc}, {rl_txt}, Mode {alt_mode}, {'BCD' if bcd else 'Binary'}"
            w3 = f"Counter {sc}, {rl_txt}, {mode_txt}, {'Binary' if bcd else 'BCD'}"
            choices = [desc, w1, w2, w3]
            rng.shuffle(choices)
            return {
                "id": f"drill_8253_dec_{rng.randint(1000,9999)}",
                "chip": "8253",
                "topic": "8253_control",
                "direction": "decode",
                "prompt": f"Decode 8253 PIT Control Word {expected:02X}h ({expected:08b}b):",
                "given_byte": expected,
                "choices": choices,
                "expected_choice": desc,
                "expected_byte": expected,
                "explanation": decode_8253_control(expected)["summary"],
            }

    else:  # 8259
        sub = rng.choice(["icw1", "icw4", "ocw2", "ocw1"])
        if sub == "icw1":
            ltim = rng.randint(0, 1)
            sngl = rng.randint(0, 1)
            ic4 = rng.choice([1, 1, 0])
            expected = 0x10 | (ltim << 3) | (sngl << 1) | ic4
            desc = f"ICW1: {'Level' if ltim else 'Edge'}-triggered, {'Single' if sngl else 'Cascade'} mode, {'ICW4 needed' if ic4 else 'No ICW4'}"
            labels = ["D7(0)", "D6(0)", "D5(0)", "D4(1)", "D3(LTIM)", "D2(ADI=0)", "D1(SNGL)", "D0(IC4)"]
        elif sub == "icw4":
            sfnm = rng.choice([0, 0, 1])
            aeoi = rng.randint(0, 1)
            expected = (sfnm << 4) | (aeoi << 1) | 0x01
            desc = f"ICW4: 8086 mode, {'Auto EOI' if aeoi else 'Normal EOI'}, Non-buffered, SFNM={'Enabled' if sfnm else 'Disabled'}"
            labels = ["D7(0)", "D6(0)", "D5(0)", "D4(SFNM)", "D3(BUF)", "D2(M/S)", "D1(AEOI)", "D0(uPM=1)"]
        elif sub == "ocw2":
            if rng.random() < 0.4:
                expected = 0x20
                desc = "OCW2: Non-Specific EOI (20h)"
            else:
                ir = rng.randint(0, 7)
                expected = 0x60 | ir
                desc = f"OCW2: Specific EOI for IR{ir}"
            labels = ["D7(R)", "D6(SL)", "D5(EOI)", "D4(0)", "D3(0)", "D2(L2)", "D1(L1)", "D0(L0)"]
        else:
            ir_enable = sorted(rng.sample(range(8), k=rng.choice([1, 2])))
            expected = 0xFF
            for ir in ir_enable:
                expected &= ~(1 << ir)
            names = " and ".join(f"IR{i}" for i in ir_enable)
            desc = f"OCW1 (IMR): Enable ONLY {names} (mask all other IR lines)"
            labels = [f"M{i}" for i in range(7, -1, -1)]

        if d == "encode":
            return {
                "id": f"drill_8259_{sub}_{rng.randint(1000,9999)}",
                "chip": "8259",
                "topic": f"8259_{sub}",
                "direction": "encode",
                "prompt": f"Encode 8259A {desc}.",
                "expected_byte": expected,
                "expected_hex": f"{expected:02X}h",
                "expected_bin": f"{expected:08b}",
                "bit_labels": labels,
                "explanation": f"{desc} -> {expected:02X}h ({expected:08b}b)",
            }
        else:
            w1 = f"ICW1: Edge-triggered, Cascade, No ICW4" if sub != "icw1" else f"ICW1: {'Edge' if (expected & 8) else 'Level'}-triggered, {'Cascade' if (expected & 2) else 'Single'} mode"
            w2 = f"OCW2: Non-Specific EOI" if expected != 0x20 else "OCW2: Specific EOI for IR0"
            w3 = f"ICW4: 8085 mode, Auto EOI"
            choices = [desc, w1, w2, w3]
            rng.shuffle(choices)
            return {
                "id": f"drill_8259_{sub}_dec_{rng.randint(1000,9999)}",
                "chip": "8259",
                "topic": f"8259_{sub}",
                "direction": "decode",
                "prompt": f"Decode 8259A command byte {expected:02X}h ({expected:08b}b):",
                "given_byte": expected,
                "choices": choices,
                "expected_choice": desc,
                "expected_byte": expected,
                "explanation": f"{expected:02X}h ({expected:08b}b) = {desc}",
            }


def grade_drill(drill: dict[str, Any], answer: str) -> dict[str, Any]:
    """Grade an Encode or Decode drill and return exact bit-diff diagnostics."""
    direction = drill["direction"]
    if direction == "decode":
        expected_choice = drill["expected_choice"]
        correct = answer.strip().lower() == expected_choice.strip().lower()
        return {
            "correct": correct,
            "expected": expected_choice,
            "submitted": answer.strip(),
            "explanation": drill["explanation"],
            "bit_diffs": [],
            "wrong_bits": [],
        }

    # Encode drill
    expected = int(drill["expected_byte"]) & 0xFF
    sub_val = _parse_byte_answer(answer)
    exp_bits = byte_to_bits(expected)
    labels = drill.get("bit_labels", [f"D{i}" for i in range(7, -1, -1)])

    if sub_val is None:
        return {
            "correct": False,
            "expected": f"{expected:02X}h ({expected:08b}b)",
            "submitted": answer.strip() or "(empty)",
            "explanation": f"Could not parse '{answer}' as an 8-bit hex (e.g. 80h) or binary (e.g. 10000000b) byte. {drill['explanation']}",
            "bit_diffs": [{"bit": labels[i], "expected": exp_bits[i], "actual": None, "match": False} for i in range(8)],
            "wrong_bits": [f"D{7 - i}" for i in range(8)],
        }

    sub_bits = byte_to_bits(sub_val)
    bit_diffs = []
    wrong_bits = []
    for i in range(8):
        match = (exp_bits[i] == sub_bits[i])
        if not match:
            wrong_bits.append(f"D{7 - i}")
        bit_diffs.append({
            "bit": labels[i],
            "bit_name": f"D{7 - i}",
            "expected": exp_bits[i],
            "actual": sub_bits[i],
            "match": match,
        })

    return {
        "correct": sub_val == expected,
        "expected": f"{expected:02X}h ({expected:08b}b)",
        "submitted": f"{sub_val:02X}h ({sub_val:08b}b)",
        "explanation": drill["explanation"],
        "bit_diffs": bit_diffs,
        "wrong_bits": wrong_bits,
    }
