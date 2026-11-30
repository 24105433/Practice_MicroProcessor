"""Control-word encoders/decoders for the 8255A PPI, 8253 PIT and 8259A PIC.

Every word is described by a table of bit *fields*. The same table drives the
encoder, the decoder, the bit-by-bit explanation, the sandbox UI and the drill
generator, so there is exactly one place where each datasheet bitfield lives.
Source of truth: .claude/skills/x86-interfacing-spec/references/*.md
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any


class ControlWordError(ValueError):
    """Raised for values that are invalid for the chip (e.g. SC=11 on an 8253)."""


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    hi: int
    lo: int
    options: tuple[tuple[int, str], ...]
    aliases: dict[int, int] = field(default_factory=dict)  # raw bits -> canonical value
    fixed: int | None = None  # constant bits (flag / must-be-zero)
    invalid: dict[int, str] = field(default_factory=dict)  # raw bits -> error text

    @property
    def width(self) -> int:
        return self.hi - self.lo + 1

    @property
    def bits_name(self) -> str:
        return f"D{self.hi}" if self.hi == self.lo else f"D{self.hi}-D{self.lo}"

    def option_label(self, value: int) -> str:
        for v, lab in self.options:
            if v == value:
                return lab
        return f"{value:0{self.width}b}"

    def to_json(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "hi": self.hi,
            "lo": self.lo,
            "bits": self.bits_name,
            "fixed": self.fixed,
            "aliases": {str(k): v for k, v in self.aliases.items()},
            "invalid": {str(k): v for k, v in self.invalid.items()},
            "options": [{"value": v, "label": lab, "bits": f"{v:0{self.width}b}"} for v, lab in self.options],
        }


@dataclass(frozen=True)
class Word:
    kind: str
    chip: str
    name: str
    target: str  # which register / A0 the word is written to
    fields: tuple[Field, ...]
    note: str = ""

    def field(self, key: str) -> Field:
        for f in self.fields:
            if f.key == key:
                return f
        raise KeyError(key)

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "chip": self.chip,
            "name": self.name,
            "target": self.target,
            "note": self.note,
            "fields": [f.to_json() for f in self.fields],
        }


def _io(dir_label: str) -> tuple[tuple[int, str], ...]:
    return ((0, f"{dir_label} Output"), (1, f"{dir_label} Input"))


# --------------------------------------------------------------------------- 8255
PPI_MODE = Word(
    "8255_mode", "8255", "8255 Mode Set Word", "Control Register (A1A0=11)",
    (
        Field("flag", "Mode-set flag", 7, 7, ((1, "1 = Mode Set"),), fixed=1),
        Field("ga_mode", "Group A mode", 6, 5, ((0, "Mode 0"), (1, "Mode 1"), (2, "Mode 2")), aliases={3: 2}),
        Field("port_a", "Port A", 4, 4, _io("Port A")),
        Field("pc_upper", "Port C upper (PC7-PC4)", 3, 3, _io("PC upper")),
        Field("gb_mode", "Group B mode", 2, 2, ((0, "Mode 0"), (1, "Mode 1"))),
        Field("port_b", "Port B", 1, 1, _io("Port B")),
        Field("pc_lower", "Port C lower (PC3-PC0)", 0, 0, _io("PC lower")),
    ),
    "D7=1 selects mode set. 1 = input, 0 = output.",
)

PPI_BSR = Word(
    "8255_bsr", "8255", "8255 Bit Set/Reset Word", "Control Register (A1A0=11)",
    (
        Field("flag", "BSR flag", 7, 7, ((0, "0 = BSR"),), fixed=0),
        Field("unused", "Don't care (write 000)", 6, 4, ((0, "000"),), fixed=0),
        Field("bit", "Port C bit select", 3, 1, tuple((i, f"PC{i}") for i in range(8))),
        Field("action", "Set / Reset", 0, 0, ((0, "Reset (0)"), (1, "Set (1)"))),
    ),
    "D7=0 selects BSR. Written to the CONTROL address, never to Port C.",
)

# --------------------------------------------------------------------------- 8253
PIT_MODES = (
    (0, "Mode 0 - Interrupt on Terminal Count"),
    (1, "Mode 1 - One-Shot"),
    (2, "Mode 2 - Rate Generator"),
    (3, "Mode 3 - Square Wave"),
    (4, "Mode 4 - SW Triggered Strobe"),
    (5, "Mode 5 - HW Triggered Strobe"),
)
PIT_CW = Word(
    "8253_cw", "8253", "8253 Control Word", "Control Word register (A1A0=11)",
    (
        Field("sc", "Select counter (SC1-SC0)", 7, 6, ((0, "Counter 0"), (1, "Counter 1"), (2, "Counter 2")),
              invalid={3: "SC1SC0=11 is invalid on the 8253 (read-back exists only on the 8254)"}),
        Field("rl", "Read/Load (RL1-RL0)", 5, 4,
              ((0, "Counter Latch"), (1, "LSB only"), (2, "MSB only"), (3, "LSB then MSB"))),
        Field("mode", "Mode (M2-M0)", 3, 1, PIT_MODES, aliases={6: 2, 7: 3}),
        Field("bcd", "Count format", 0, 0, ((0, "16-bit Binary"), (1, "4-decade BCD"))),
    ),
    "Modes 2/3 are x10/x11; the encoder writes M2=0.",
)

# --------------------------------------------------------------------------- 8259
PIC_ICW1 = Word(
    "8259_icw1", "8259", "8259 ICW1", "A0=0 (command port)",
    (
        Field("a75", "A7-A5 (8086: 000)", 7, 5, ((0, "000"),), fixed=0),
        Field("flag", "ICW1 flag (D4)", 4, 4, ((1, "1 = ICW1"),), fixed=1),
        Field("ltim", "Trigger (LTIM)", 3, 3, ((0, "Edge triggered"), (1, "Level triggered"))),
        Field("adi", "ADI (8086: 0)", 2, 2, ((0, "0"),), fixed=0),
        Field("sngl", "SNGL", 1, 1, ((0, "Cascade"), (1, "Single"))),
        Field("ic4", "IC4", 0, 0, ((0, "No ICW4"), (1, "ICW4 needed"))),
    ),
    "8086 systems always set IC4=1.",
)
PIC_ICW2 = Word(
    "8259_icw2", "8259", "8259 ICW2", "A0=1 (data port)",
    (
        Field("t73", "Base vector type T7-T3", 7, 3, tuple((i, f"{i * 8:02X}h") for i in range(32))),
        Field("low", "D2-D0 (000)", 2, 0, ((0, "000"),), fixed=0),
    ),
    "Base type is a multiple of 8. IRn uses type base+n.",
)
PIC_ICW3_MASTER = Word(
    "8259_icw3m", "8259", "8259 ICW3 (Master)", "A0=1 (data port)",
    tuple(Field(f"s{i}", f"S{i} (IR{i})", i, i, ((0, f"IR{i}: no slave"), (1, f"IR{i}: slave"))) for i in range(7, -1, -1)),
    "Only sent when SNGL=0. 1 = a slave 8259 is wired to that IR input.",
)
PIC_ICW3_SLAVE = Word(
    "8259_icw3s", "8259", "8259 ICW3 (Slave)", "A0=1 (data port)",
    (
        Field("zero", "D7-D3 (00000)", 7, 3, ((0, "00000"),), fixed=0),
        Field("id", "Slave ID (ID2-ID0)", 2, 0, tuple((i, f"ID {i} (master IR{i})") for i in range(8))),
    ),
    "Slave ID = the master IR line the slave's INT pin drives.",
)
PIC_ICW4 = Word(
    "8259_icw4", "8259", "8259 ICW4", "A0=1 (data port)",
    (
        Field("zero", "D7-D5 (000)", 7, 5, ((0, "000"),), fixed=0),
        Field("sfnm", "SFNM", 4, 4, ((0, "Normal nesting"), (1, "Special fully nested"))),
        Field("buf", "BUF, M/S", 3, 2, ((0, "Non-buffered"), (2, "Buffered slave"), (3, "Buffered master")),
              aliases={1: 0}),
        Field("aeoi", "AEOI", 1, 1, ((0, "Normal EOI"), (1, "Auto EOI"))),
        Field("upm", "uPM", 0, 0, ((0, "8080/8085 mode"), (1, "8086/8088 mode"))),
    ),
    "Only sent when IC4=1. 8086 needs uPM=1.",
)
PIC_OCW1 = Word(
    "8259_ocw1", "8259", "8259 OCW1 (IMR)", "A0=1 (data port)",
    tuple(Field(f"m{i}", f"M{i} (IR{i})", i, i, ((0, f"IR{i} enabled"), (1, f"IR{i} masked"))) for i in range(7, -1, -1)),
    "1 = masked (disabled), 0 = enabled.",
)
PIC_OCW2 = Word(
    "8259_ocw2", "8259", "8259 OCW2", "A0=0 (command port)",
    (
        Field("cmd", "R, SL, EOI", 7, 5, (
            (1, "001 Non-specific EOI"),
            (3, "011 Specific EOI"),
            (5, "101 Rotate on non-specific EOI"),
            (4, "100 Rotate in AEOI (set)"),
            (0, "000 Rotate in AEOI (clear)"),
            (7, "111 Rotate on specific EOI"),
            (6, "110 Set priority"),
            (2, "010 No operation"),
        )),
        Field("d43", "D4-D3 (00 = OCW2)", 4, 3, ((0, "00"),), fixed=0),
        Field("level", "IR level L2-L0", 2, 0, tuple((i, f"IR{i}") for i in range(8))),
    ),
    "Non-specific EOI = 20h. Specific EOI = 60h + IR level.",
)

WORDS: dict[str, Word] = {w.kind: w for w in (
    PPI_MODE, PPI_BSR, PIT_CW, PIC_ICW1, PIC_ICW2, PIC_ICW3_MASTER, PIC_ICW3_SLAVE, PIC_ICW4, PIC_OCW1, PIC_OCW2,
)}


def get_word(kind: str) -> Word:
    try:
        return WORDS[kind]
    except KeyError as exc:
        raise ControlWordError(f"Unknown control word kind '{kind}'") from exc


# --------------------------------------------------------------------------- generic encode/decode
def encode(kind: str, values: dict[str, int]) -> int:
    word = get_word(kind)
    byte = 0
    for f in word.fields:
        if f.fixed is not None:
            v = f.fixed
        else:
            if f.key not in values:
                raise ControlWordError(f"Missing field '{f.key}' for {word.name}")
            v = int(values[f.key])
            if v in f.invalid:
                raise ControlWordError(f.invalid[v])
            if v not in [o[0] for o in f.options]:
                raise ControlWordError(f"Value {v} is not valid for {f.label}")
        byte |= (v & ((1 << f.width) - 1)) << f.lo
    return byte


def _raw(byte: int, f: Field) -> int:
    return (byte >> f.lo) & ((1 << f.width) - 1)


def decode(kind: str, byte: int) -> dict[str, int]:
    """Return canonical field values. Raises ControlWordError for invalid bit patterns."""
    word = get_word(kind)
    if not 0 <= byte <= 0xFF:
        raise ControlWordError("Control words are 8-bit (00h-FFh)")
    out: dict[str, int] = {}
    for f in word.fields:
        raw = _raw(byte, f)
        if f.fixed is not None:
            if raw != f.fixed:
                raise ControlWordError(
                    f"{f.bits_name} must be {f.fixed:0{f.width}b} for {word.name} ({f.label}), got {raw:0{f.width}b}")
            continue
        if raw in f.invalid:
            raise ControlWordError(f.invalid[raw])
        out[f.key] = f.aliases.get(raw, raw)
    return out


def explain(kind: str, byte: int) -> list[dict[str, Any]]:
    """Bit-by-bit breakdown, MSB first."""
    word = get_word(kind)
    rows = []
    for f in word.fields:
        raw = _raw(byte, f)
        canonical = f.aliases.get(raw, raw)
        if f.fixed is not None:
            meaning = f.options[0][1] if raw == f.fixed else f"INVALID (must be {f.fixed:0{f.width}b})"
        elif raw in f.invalid:
            meaning = f"INVALID: {f.invalid[raw]}"
        else:
            meaning = f.option_label(canonical)
        rows.append({"bits": f.bits_name, "field": f.label, "key": f.key, "raw": f"{raw:0{f.width}b}", "meaning": meaning})
    return rows


def describe(kind: str, byte: int) -> str:
    return "; ".join(f"{r['field']}: {r['meaning']}" for r in explain(kind, byte)
                     if get_word(kind).field(r["key"]).fixed is None)


def bit_diff(kind: str, expected: int, given: int) -> dict[str, Any]:
    """Explain exactly which bits differ between the correct word and the user's answer."""
    word = get_word(kind)
    wrong_bits = [b for b in range(7, -1, -1) if ((expected ^ given) >> b) & 1]
    fields = []
    for f in word.fields:
        e, g = _raw(expected, f), _raw(given, f)
        if e != g:
            want = f.option_label(f.aliases.get(e, e)) if f.fixed is None else f.options[0][1]
            got = (f.option_label(f.aliases.get(g, g)) if f.fixed is None and g not in f.invalid
                   else f"{g:0{f.width}b}")
            fields.append({
                "bits": f.bits_name,
                "field": f.label,
                "expected": f"{e:0{f.width}b}",
                "given": f"{g:0{f.width}b}",
                "message": f"{f.bits_name} ({f.label}): you have {g:0{f.width}b} ({got}) but it must be "
                           f"{e:0{f.width}b} ({want}).",
            })
    return {"wrong_bits": wrong_bits, "fields": fields}


# --------------------------------------------------------------------------- convenience encoders
def ppi_mode_word(ga_mode=0, port_a_in=False, pc_upper_in=False, gb_mode=0, port_b_in=False, pc_lower_in=False) -> int:
    return encode("8255_mode", {"ga_mode": ga_mode, "port_a": int(port_a_in), "pc_upper": int(pc_upper_in),
                                "gb_mode": gb_mode, "port_b": int(port_b_in), "pc_lower": int(pc_lower_in)})


def ppi_bsr_word(bit: int, set_bit: bool) -> int:
    return encode("8255_bsr", {"bit": bit, "action": int(set_bit)})


def decode_8255(byte: int) -> dict[str, Any]:
    kind = "8255_mode" if byte & 0x80 else "8255_bsr"
    return {"kind": kind, "fields": decode(kind, byte), "explain": explain(kind, byte)}


def pit_control_word(counter: int, rl: int = 3, mode: int = 0, bcd: bool = False) -> int:
    return encode("8253_cw", {"sc": counter, "rl": rl, "mode": mode, "bcd": int(bcd)})


def pic_icw1(level: bool = False, single: bool = True, ic4: bool = True) -> int:
    return encode("8259_icw1", {"ltim": int(level), "sngl": int(single), "ic4": int(ic4)})


def pic_icw2(base_type: int) -> int:
    if base_type % 8 or not 0 <= base_type <= 0xF8:
        raise ControlWordError("ICW2 base type must be a multiple of 8 (00h, 08h, ... F8h)")
    return encode("8259_icw2", {"t73": base_type >> 3})


def pic_icw3_master(slave_irs: list[int]) -> int:
    return sum(1 << i for i in set(slave_irs))


def pic_icw3_slave(slave_id: int) -> int:
    return encode("8259_icw3s", {"id": slave_id})


def pic_icw4(sfnm=False, buf=0, aeoi=False, upm=True) -> int:
    return encode("8259_icw4", {"sfnm": int(sfnm), "buf": buf, "aeoi": int(aeoi), "upm": int(upm)})


def pic_ocw1(enabled_irs: list[int]) -> int:
    return 0xFF & ~sum(1 << i for i in set(enabled_irs))


def pic_eoi(ir_level: int | None = None) -> int:
    """OCW2: non-specific EOI (20h) or specific EOI (60h + level)."""
    if ir_level is None:
        return 0x20
    if not 0 <= ir_level <= 7:
        raise ControlWordError("IR level must be 0..7")
    return 0x60 + ir_level


def identify_pic_a0_0(byte: int) -> str:
    """Which word is a byte written to A0=0? (D4=1 ICW1, D4D3=00 OCW2, D4D3=01 OCW3)."""
    if byte & 0x10:
        return "ICW1"
    return "OCW3" if byte & 0x08 else "OCW2"


# --------------------------------------------------------------------------- 8253 count calculator
def _num(x: float) -> str:
    x = float(x)
    return f"{int(x):,}" if x.is_integer() else f"{x:,.6g}"


def pit_count(f_clk: float, f_out: float | None = None, delay_s: float | None = None, bcd: bool = False) -> dict[str, Any]:
    if f_clk <= 0:
        raise ControlWordError("Clock frequency must be positive")
    if f_out:
        n_exact = f_clk / f_out
        formula = f"N = f_clk / f_out = {_num(f_clk)} Hz / {_num(f_out)} Hz = {_num(n_exact)}"
    elif delay_s:
        n_exact = delay_s * f_clk
        formula = f"N = delay x f_clk = {_num(delay_s)} s x {_num(f_clk)} Hz = {_num(n_exact)}"
    else:
        raise ControlWordError("Give either an output frequency or a delay")
    n = round(n_exact)
    max_n = 10000 if bcd else 65536
    result: dict[str, Any] = {"formula": formula, "n_exact": n_exact, "n": n, "bcd": bcd, "max": max_n,
                              "integer": abs(n_exact - n) < 1e-9}
    steps = [formula]
    if not result["integer"]:
        steps.append(f"N is not an integer; rounding to {n} (actual output {_num(f_clk / n) if n else 0} Hz).")
    if n < 1:
        raise ControlWordError("Count rounds to 0; the output frequency is higher than the clock")
    if n > max_n:
        result.update(fits=False, cascade=_cascade_split(n, max_n))
        steps.append(f"N = {n} exceeds the {'BCD' if bcd else 'binary'} maximum {max_n}: cascade two counters "
                     f"(OUT of one -> CLK of the next), e.g. {result['cascade'][0]} x {result['cascade'][1]}.")
        result["steps"] = steps
        return result
    load = 0 if n == max_n else n
    if bcd:
        load = int(str(load), 16)  # decimal digits become nibbles
    lsb, msb = load & 0xFF, (load >> 8) & 0xFF
    eight_bit = n <= (99 if bcd else 255)
    result.update(fits=True, load=load, load_hex=f"{load:04X}h", lsb=lsb, msb=msb,
                  eight_bit=eight_bit, rl=1 if eight_bit else 3,
                  rl_label="LSB only (RL=01)" if eight_bit else "LSB then MSB (RL=11)")
    if n == max_n:
        steps.append(f"N = {max_n} is the maximum count and is loaded as 0000h.")
    if bcd:
        steps.append(f"BCD: each decimal digit becomes one nibble -> {load:04X}h.")
    else:
        steps.append(f"{n} decimal = {load:04X}h.")
    if eight_bit:
        steps.append(f"N fits in 8 bits, so RL=01 (LSB only) works: write {lsb:02X}h.")
    else:
        steps.append(f"N needs 16 bits: RL=11, write LSB {lsb:02X}h first, then MSB {msb:02X}h to the same counter.")
    result["steps"] = steps
    return result


def _cascade_split(n: int, max_n: int) -> tuple[int, int]:
    for a in range(2, max_n + 1):
        if n % a == 0 and n // a <= max_n:
            return (n // a, a) if n // a >= a else (a, n // a)
    a = -(-n // max_n)
    return (max_n, a)


# --------------------------------------------------------------------------- 8259 sequence / IVT
def pic_ivt(base_type: int, ir: int) -> dict[str, Any]:
    if base_type % 8:
        raise ControlWordError("Base type must be a multiple of 8")
    if not 0 <= ir <= 7:
        raise ControlWordError("IR must be 0..7")
    t = base_type + ir
    addr = t * 4
    return {
        "type": t, "type_hex": f"{t:02X}h", "address": addr, "address_hex": f"{addr:04X}h",
        "ip_at": f"0000:{addr:04X}h", "cs_at": f"0000:{addr + 2:04X}h",
        "explain": f"IR{ir} -> type {base_type:02X}h + {ir} = {t:02X}h; IVT byte address = {t:02X}h x 4 = {addr:04X}h "
                   f"(IP at 0000:{addr:04X}h, CS at 0000:{addr + 2:04X}h).",
    }


def pic_sequence(level=False, single=True, base_type=0x08, slave_irs=None, slave_id=None,
                 sfnm=False, buf=0, aeoi=False, enabled_irs=None, cmd_port=None, data_port=None) -> list[dict[str, Any]]:
    """Ordered ICW1..ICW4 + OCW1 sequence for one 8259 with explanations."""
    seq = []

    def add(name, kind, value, a0):
        port = cmd_port if a0 == 0 else data_port
        seq.append({"name": name, "kind": kind, "value": value, "hex": f"{value:02X}h", "a0": a0,
                    "port": port, "explain": describe(kind, value) if kind != "8259_icw3m" else
                    ("slaves on " + (", ".join(f"IR{i}" for i in range(8) if value >> i & 1) or "none"))})

    add("ICW1", "8259_icw1", pic_icw1(level, single, True), 0)
    add("ICW2", "8259_icw2", pic_icw2(base_type), 1)
    if not single:
        if slave_id is not None:
            add("ICW3 (slave)", "8259_icw3s", pic_icw3_slave(slave_id), 1)
        else:
            add("ICW3 (master)", "8259_icw3m", pic_icw3_master(slave_irs or []), 1)
    add("ICW4", "8259_icw4", pic_icw4(sfnm, buf, aeoi, True), 1)
    if enabled_irs is not None:
        add("OCW1 (IMR)", "8259_ocw1", pic_ocw1(enabled_irs), 1)
    return seq


# --------------------------------------------------------------------------- drills
DRILL_KINDS = {
    "8255": ["8255_mode", "8255_mode", "8255_bsr"],
    "8253": ["8253_cw"],
    "8259": ["8259_icw1", "8259_icw2", "8259_icw4", "8259_ocw1", "8259_ocw2", "8259_icw3m", "8259_icw3s"],
}
COMMON_BASES = [0x08, 0x10, 0x20, 0x40, 0x48, 0x50, 0x60, 0x70, 0x80, 0xA0, 0xC0, 0xF0]


def _random_values(kind: str, rng: random.Random) -> dict[str, int]:
    word = get_word(kind)
    vals = {}
    for f in word.fields:
        if f.fixed is not None:
            continue
        vals[f.key] = rng.choice([o[0] for o in f.options])
    if kind == "8259_icw2":
        vals["t73"] = rng.choice(COMMON_BASES) >> 3
    if kind == "8259_icw1":
        vals["ic4"] = 1  # 8086 always needs ICW4
    if kind == "8259_icw4":
        vals["upm"] = 1 if rng.random() < 0.85 else 0
    if kind == "8259_ocw2":
        vals["cmd"] = rng.choice([1, 1, 3, 3, 5, 7, 6])
        if vals["cmd"] in (1, 5):
            vals["level"] = 0
    if kind == "8253_cw" and rng.random() < 0.6:
        vals["rl"] = 3
    return vals


def make_drill(chip: str | None = None, mode: str | None = None, kind: str | None = None,
               seed: int | None = None) -> dict[str, Any]:
    rng = random.Random(seed)
    if kind is None:
        chip = chip or rng.choice(list(DRILL_KINDS))
        kind = rng.choice(DRILL_KINDS[chip])
    word = get_word(kind)
    mode = mode or rng.choice(["encode", "decode"])
    vals = _random_values(kind, rng)
    value = encode(kind, vals)
    spec = [{"key": f.key, "field": f.label, "bits": f.bits_name, "meaning": f.option_label(vals[f.key])}
            for f in word.fields if f.fixed is None]
    if mode == "encode":
        prompt = f"Write the {word.name} (hex) for: " + "; ".join(f"{s['field']} = {s['meaning']}" for s in spec)
    else:
        prompt = f"Decode {value:02X}h as a {word.name}: choose the setting of every field."
    return {"kind": kind, "chip": word.chip, "mode": mode, "name": word.name, "target": word.target,
            "prompt": prompt, "spec": spec, "value": value, "hex": f"{value:02X}h",
            "word": word.to_json()}


def parse_hex(text: str | int) -> int:
    if isinstance(text, int):
        return text
    t = str(text).strip().upper().replace(" ", "")
    if t.endswith("H"):
        t = t[:-1]
    if t.startswith("0X"):
        t = t[2:]
    if t.endswith("B") and set(t[:-1]) <= {"0", "1"} and len(t) > 2:
        return int(t[:-1], 2)
    if not t:
        raise ValueError("empty value")
    return int(t, 16)


def grade_drill(kind: str, mode: str, value: int, answer: Any) -> dict[str, Any]:
    """Grade an encode answer (hex string) or decode answer (dict of field -> value)."""
    word = get_word(kind)
    if mode == "encode":
        try:
            given = parse_hex(answer)
        except (TypeError, ValueError):
            return {"correct": False, "expected": f"{value:02X}h", "message": f"'{answer}' is not a hex byte.",
                    "explain": explain(kind, value), "diff": None}
        if not 0 <= given <= 0xFF:
            return {"correct": False, "expected": f"{value:02X}h", "message": "A control word is one byte (00h-FFh).",
                    "explain": explain(kind, value), "diff": None}
        correct = given == value
        # Aliased encodings (e.g. 8253 mode 2 as 110) count as correct.
        if not correct:
            try:
                correct = decode(kind, given) == decode(kind, value)
            except ControlWordError:
                correct = False
        diff = None if correct else bit_diff(kind, value, given)
        return {"correct": correct, "expected": f"{value:02X}h", "given": f"{given:02X}h",
                "expected_bin": f"{value:08b}", "given_bin": f"{given:08b}",
                "message": "Correct!" if correct else f"Expected {value:02X}h ({value:08b}b), you entered "
                                                      f"{given:02X}h ({given:08b}b).",
                "explain": explain(kind, value), "diff": diff}
    # decode mode
    truth = decode(kind, value)
    answer = answer or {}
    wrong = []
    for f in word.fields:
        if f.fixed is not None:
            continue
        g = answer.get(f.key)
        try:
            g = int(g) if g is not None else None
        except (TypeError, ValueError):
            g = None
        if g != truth[f.key]:
            raw = _raw(value, f)
            wrong.append({"key": f.key, "bits": f.bits_name, "field": f.label,
                          "expected": f.option_label(truth[f.key]),
                          "given": f.option_label(g) if g is not None else "(blank)",
                          "message": f"{f.bits_name} = {raw:0{f.width}b} -> {f.label} is "
                                     f"{f.option_label(truth[f.key])}."})
    return {"correct": not wrong, "expected": truth, "wrong": wrong,
            "message": "Correct!" if not wrong else f"{len(wrong)} field(s) wrong.",
            "explain": explain(kind, value)}


def all_words_json() -> list[dict[str, Any]]:
    return [w.to_json() for w in WORDS.values()]
