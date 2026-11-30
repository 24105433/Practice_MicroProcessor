"""
Stateful Intel 8255A PPI, 8253 PIT, and 8259A PIC hardware models and I/O bus.

All register layouts, bitfields, and state transitions strictly follow the Intel
datasheets documented in `.agents/skills/x86-hardware-spec/references/`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def byte_to_bits(val: int, width: int = 8) -> list[int]:
    """Return MSB-first list of bits [D(width-1), ..., D0]."""
    return [(val >> i) & 1 for i in range(width - 1, -1, -1)]


def decode_bcd_16(raw: int) -> tuple[int, bool]:
    """Decode a 16-bit 4-decade BCD value. 0000h represents 10000."""
    n3 = (raw >> 12) & 0xF
    n2 = (raw >> 8) & 0xF
    n1 = (raw >> 4) & 0xF
    n0 = raw & 0xF
    valid = all(n <= 9 for n in (n3, n2, n1, n0))
    if not valid:
        return (raw if raw != 0 else 10000), False
    val = n3 * 1000 + n2 * 100 + n1 * 10 + n0
    return (10000 if val == 0 else val), True


def generate_8253_waveform(mode: int, count: int, cycles: int = 16) -> dict[str, Any]:
    """
    Generate discrete clock-by-clock output levels (0 or 1) and SVG polyline metadata
    for Intel 8253 Modes 0-5.

    When `count` exceeds the display window, uses a scaled representative period
    while reporting the true hardware count `N`.
    """
    n_true = max(1, int(count))
    # Pick a clear visual N for waveform plotting while preserving odd/even behavior
    if n_true <= 10:
        n_vis = n_true
        scaled = False
    else:
        n_vis = 5 if (n_true % 2 == 1) else 6
        scaled = True

    n_vis = max(2, n_vis) if mode in (2, 3) else max(1, n_vis)
    total_clks = max(cycles, n_vis * 2 + 4)

    clk_trace: list[int] = []
    gate_trace: list[int] = [1] * total_clks
    out_trace: list[int] = []

    if mode == 0:
        # Mode 0: Interrupt on Terminal Count
        # OUT=0 after CW & during N clocks (starting after load at clk 1), then 1
        for t in range(total_clks):
            out_trace.append(0 if t <= n_vis else 1)
    elif mode == 1:
        # Mode 1: Hardware Retriggerable One-Shot
        # Gate rises at t=2; OUT starts HIGH, goes LOW for N clocks after trigger, then HIGH
        gate_trace = [0, 0, 1, 1] + [0] * (total_clks - 4)
        for t in range(total_clks):
            if 2 < t <= 2 + n_vis:
                out_trace.append(0)
            else:
                out_trace.append(1)
    elif mode == 2:
        # Mode 2: Rate Generator (HIGH for N-1 clocks, LOW for 1 clock, periodic)
        for t in range(total_clks):
            pos = t % n_vis
            out_trace.append(0 if pos == (n_vis - 1) else 1)
    elif mode == 3:
        # Mode 3: Square Wave Generator
        # Even N: N/2 high, N/2 low. Odd N: (N+1)/2 high, (N-1)/2 low.
        high_len = (n_vis + 1) // 2
        for t in range(total_clks):
            pos = t % n_vis
            out_trace.append(1 if pos < high_len else 0)
    elif mode == 4:
        # Mode 4: Software Triggered Strobe
        # OUT starts HIGH, stays HIGH for N clocks, pulses LOW for 1 clock, then HIGH
        for t in range(total_clks):
            out_trace.append(0 if t == n_vis + 1 else 1)
    elif mode == 5:
        # Mode 5: Hardware Triggered Strobe
        # Gate rises at t=2; counts N clocks while HIGH, pulses LOW for 1 clock, then HIGH
        gate_trace = [0, 0, 1, 1] + [0] * (total_clks - 4)
        for t in range(total_clks):
            out_trace.append(0 if t == 2 + n_vis + 1 else 1)
    else:
        out_trace = [1] * total_clks

    for t in range(total_clks):
        clk_trace.append(t % 2)

    mode_names = {
        0: "Mode 0: Interrupt on Terminal Count",
        1: "Mode 1: Hardware One-Shot",
        2: "Mode 2: Rate Generator",
        3: "Mode 3: Square Wave Generator",
        4: "Mode 4: Software Triggered Strobe",
        5: "Mode 5: Hardware Triggered Strobe",
    }

    return {
        "mode": mode,
        "mode_name": mode_names.get(mode, f"Mode {mode}"),
        "count_true": n_true,
        "count_visual": n_vis,
        "scaled": scaled,
        "cycles": total_clks,
        "gate": gate_trace,
        "out": out_trace,
        "high_clocks": (n_true + 1) // 2 if mode == 3 else (n_true - 1 if mode == 2 else None),
        "low_clocks": (n_true // 2) if mode == 3 else (1 if mode == 2 else None),
    }


@dataclass
class PPI8255:
    """Stateful Intel 8255A Programmable Peripheral Interface."""

    base_addr: int = 0x0300
    bus_step: int = 2
    name: str = "8255A PPI"

    control_word: int = 0x9B  # Power-on reset: all ports Input, Mode 0
    group_a_mode: int = 0
    group_b_mode: int = 0
    dir_a: str = "IN"
    dir_b: str = "IN"
    dir_c_upper: str = "IN"
    dir_c_lower: str = "IN"

    port_a_out: int = 0x00
    port_b_out: int = 0x00
    port_c_out: int = 0x00

    port_a_in: int = 0x00
    port_b_in: int = 0x00
    port_c_in: int = 0x00

    last_bsr: dict[str, Any] | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def reset(self) -> None:
        self.control_word = 0x9B
        self.group_a_mode = 0
        self.group_b_mode = 0
        self.dir_a = "IN"
        self.dir_b = "IN"
        self.dir_c_upper = "IN"
        self.dir_c_lower = "IN"
        self.port_a_out = 0x00
        self.port_b_out = 0x00
        self.port_c_out = 0x00
        self.last_bsr = None
        self.history.clear()

    def port_addresses(self) -> dict[str, int]:
        return {
            "port_a": self.base_addr + 0 * self.bus_step,
            "port_b": self.base_addr + 1 * self.bus_step,
            "port_c": self.base_addr + 2 * self.bus_step,
            "control": self.base_addr + 3 * self.bus_step,
        }

    def match_offset(self, port: int) -> int | None:
        diff = port - self.base_addr
        if diff < 0 or diff % self.bus_step != 0:
            return None
        offset = diff // self.bus_step
        return offset if 0 <= offset <= 3 else None

    def register_name(self, offset: int) -> str:
        return ["Port A", "Port B", "Port C", "Control Register"][offset]

    def set_input_byte(self, port_name: str, value: int) -> None:
        val = value & 0xFF
        key = port_name.upper()
        if key in ("A", "PORT_A", "PORTA"):
            self.port_a_in = val
        elif key in ("B", "PORT_B", "PORTB"):
            self.port_b_in = val
        elif key in ("C", "PORT_C", "PORTC"):
            self.port_c_in = val
        else:
            raise ValueError(f"Unknown 8255 port: {port_name}")

    def set_input_pin(self, port_name: str, bit: int, high: bool) -> None:
        if not 0 <= bit <= 7:
            raise ValueError(f"Bit out of range: {bit}")
        key = port_name.upper()
        mask = 1 << bit
        if key in ("A", "PORT_A", "PORTA"):
            self.port_a_in = (self.port_a_in | mask) if high else (self.port_a_in & ~mask)
        elif key in ("B", "PORT_B", "PORTB"):
            self.port_b_in = (self.port_b_in | mask) if high else (self.port_b_in & ~mask)
        elif key in ("C", "PORT_C", "PORTC"):
            self.port_c_in = (self.port_c_in | mask) if high else (self.port_c_in & ~mask)
        else:
            raise ValueError(f"Unknown 8255 port: {port_name}")

    def read_offset(self, offset: int) -> int:
        if offset == 0:
            val = self.port_a_in if self.dir_a == "IN" else self.port_a_out
        elif offset == 1:
            val = self.port_b_in if self.dir_b == "IN" else self.port_b_out
        elif offset == 2:
            upper = (self.port_c_in if self.dir_c_upper == "IN" else self.port_c_out) & 0xF0
            lower = (self.port_c_in if self.dir_c_lower == "IN" else self.port_c_out) & 0x0F
            val = upper | lower
        elif offset == 3:
            # Control register is write-only on 8255A
            val = 0xFF
        else:
            raise ValueError(f"Invalid 8255 offset {offset}")

        self.history.append({"op": "READ", "offset": offset, "reg": self.register_name(offset), "value": val})
        return val

    def write_offset(self, offset: int, value: int) -> None:
        val = value & 0xFF
        if offset == 0:
            self.port_a_out = val
        elif offset == 1:
            self.port_b_out = val
        elif offset == 2:
            self.port_c_out = val
        elif offset == 3:
            if val & 0x80:
                # Mode Set (D7 = 1)
                self.control_word = val
                ga = (val >> 5) & 0x03
                self.group_a_mode = 2 if ga >= 2 else ga
                self.dir_a = "IN" if (val & 0x10) else "OUT"
                self.dir_c_upper = "IN" if (val & 0x08) else "OUT"
                self.group_b_mode = 1 if (val & 0x04) else 0
                self.dir_b = "IN" if (val & 0x02) else "OUT"
                self.dir_c_lower = "IN" if (val & 0x01) else "OUT"
                # Mode set resets output latches per Intel 8255A datasheet
                self.port_a_out = 0x00
                self.port_b_out = 0x00
                self.port_c_out = 0x00
            else:
                # BSR (D7 = 0): D3-D1 = bit (0..7), D0 = Set(1)/Reset(0)
                bit = (val >> 1) & 0x07
                set_val = val & 0x01
                if set_val:
                    self.port_c_out |= 1 << bit
                else:
                    self.port_c_out &= ~(1 << bit)
                self.last_bsr = {"word": val, "bit": bit, "value": set_val, "action": "SET" if set_val else "RESET"}
        else:
            raise ValueError(f"Invalid 8255 offset {offset}")

        self.history.append({"op": "WRITE", "offset": offset, "reg": self.register_name(offset), "value": val})

    def effective_port_a(self) -> int:
        return self.port_a_in if self.dir_a == "IN" else self.port_a_out

    def effective_port_b(self) -> int:
        return self.port_b_in if self.dir_b == "IN" else self.port_b_out

    def effective_port_c(self) -> int:
        upper = (self.port_c_in if self.dir_c_upper == "IN" else self.port_c_out) & 0xF0
        lower = (self.port_c_in if self.dir_c_lower == "IN" else self.port_c_out) & 0x0F
        return upper | lower

    def to_dict(self) -> dict[str, Any]:
        pa = self.effective_port_a()
        pb = self.effective_port_b()
        pc = self.effective_port_c()
        addrs = self.port_addresses()
        return {
            "name": self.name,
            "base_addr": self.base_addr,
            "bus_step": self.bus_step,
            "ports": {k: f"{v:04X}h" for k, v in addrs.items()},
            "port_nums": addrs,
            "control_word": self.control_word,
            "control_word_hex": f"{self.control_word:02X}h",
            "group_a_mode": self.group_a_mode,
            "group_b_mode": self.group_b_mode,
            "directions": {
                "port_a": self.dir_a,
                "port_b": self.dir_b,
                "port_c_upper": self.dir_c_upper,
                "port_c_lower": self.dir_c_lower,
            },
            "port_a": {"value": pa, "hex": f"{pa:02X}h", "bits": byte_to_bits(pa), "out": self.port_a_out, "in": self.port_a_in},
            "port_b": {"value": pb, "hex": f"{pb:02X}h", "bits": byte_to_bits(pb), "out": self.port_b_out, "in": self.port_b_in},
            "port_c": {"value": pc, "hex": f"{pc:02X}h", "bits": byte_to_bits(pc), "out": self.port_c_out, "in": self.port_c_in},
            "last_bsr": self.last_bsr,
        }


@dataclass
class PITCounter:
    """Single counter channel (0, 1, or 2) inside an Intel 8253 PIT."""

    index: int
    configured: bool = False
    control_word: int = 0x00
    rl_mode: int = 3  # 1=LSB, 2=MSB, 3=LSB then MSB
    mode: int = 0
    bcd: bool = False
    raw_reload: int = 0
    effective_count: int = 0
    bcd_valid: bool = True
    expecting_msb: bool = False
    lsb_buffer: int = 0
    count_loaded: bool = False
    latched_value: int | None = None
    read_msb_next: bool = False
    output_freq_hz: float | None = None
    period_ms: float | None = None

    def reset(self) -> None:
        self.configured = False
        self.control_word = 0x00
        self.rl_mode = 3
        self.mode = 0
        self.bcd = False
        self.raw_reload = 0
        self.effective_count = 0
        self.bcd_valid = True
        self.expecting_msb = False
        self.lsb_buffer = 0
        self.count_loaded = False
        self.latched_value = None
        self.read_msb_next = False
        self.output_freq_hz = None
        self.period_ms = None

    def to_dict(self, clock_hz: float) -> dict[str, Any]:
        rl_labels = {0: "Latch", 1: "LSB Only", 2: "MSB Only", 3: "LSB then MSB"}
        wf = generate_8253_waveform(self.mode, self.effective_count if self.effective_count > 0 else 4)
        return {
            "index": self.index,
            "configured": self.configured,
            "control_word": self.control_word,
            "control_word_hex": f"{self.control_word:02X}h",
            "rl_mode": self.rl_mode,
            "rl_label": rl_labels.get(self.rl_mode, "Unknown"),
            "mode": self.mode,
            "bcd": self.bcd,
            "bcd_valid": self.bcd_valid,
            "raw_reload": self.raw_reload,
            "raw_reload_hex": f"{self.raw_reload:04X}h",
            "effective_count": self.effective_count,
            "count_loaded": self.count_loaded,
            "expecting_msb": self.expecting_msb,
            "clock_hz": clock_hz,
            "output_freq_hz": round(self.output_freq_hz, 4) if self.output_freq_hz is not None else None,
            "period_ms": round(self.period_ms, 6) if self.period_ms is not None else None,
            "waveform": wf,
        }


@dataclass
class PIT8253:
    """Stateful Intel 8253 Programmable Interval Timer."""

    base_addr: int = 0x0310
    bus_step: int = 2
    clock_hz: float = 1_000_000.0
    name: str = "8253 PIT"
    counters: list[PITCounter] = field(default_factory=lambda: [PITCounter(0), PITCounter(1), PITCounter(2)])
    last_warning: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def reset(self) -> None:
        for c in self.counters:
            c.reset()
        self.last_warning = None
        self.history.clear()

    def port_addresses(self) -> dict[str, int]:
        return {
            "counter_0": self.base_addr + 0 * self.bus_step,
            "counter_1": self.base_addr + 1 * self.bus_step,
            "counter_2": self.base_addr + 2 * self.bus_step,
            "control": self.base_addr + 3 * self.bus_step,
        }

    def match_offset(self, port: int) -> int | None:
        diff = port - self.base_addr
        if diff < 0 or diff % self.bus_step != 0:
            return None
        offset = diff // self.bus_step
        return offset if 0 <= offset <= 3 else None

    def register_name(self, offset: int) -> str:
        return ["Counter 0", "Counter 1", "Counter 2", "Control Word"][offset]

    def _finalize_count(self, c: PITCounter) -> None:
        c.count_loaded = True
        if c.bcd:
            eff, valid = decode_bcd_16(c.raw_reload)
            c.effective_count = eff
            c.bcd_valid = valid
        else:
            c.effective_count = 65536 if c.raw_reload == 0 else c.raw_reload
            c.bcd_valid = True
        c.output_freq_hz = self.clock_hz / c.effective_count
        c.period_ms = (c.effective_count / self.clock_hz) * 1000.0

    def write_offset(self, offset: int, value: int) -> None:
        val = value & 0xFF
        if offset == 3:
            sc = (val >> 6) & 0x03
            if sc == 3:
                self.last_warning = f"SC=11 ({val:02X}h) is invalid on Intel 8253 (Read-Back exists only on 8254)."
                self.history.append({"op": "WRITE", "offset": 3, "reg": "Control Word", "value": val, "warning": self.last_warning})
                return
            c = self.counters[sc]
            rl = (val >> 4) & 0x03
            if rl == 0:
                # Counter Latch Command: snapshot current count without changing mode
                c.latched_value = c.raw_reload
                c.read_msb_next = False
                self.last_warning = None
            else:
                mode_raw = (val >> 1) & 0x07
                if mode_raw == 6:
                    mode_raw = 2
                elif mode_raw == 7:
                    mode_raw = 3
                c.configured = True
                c.control_word = val
                c.rl_mode = rl
                c.mode = mode_raw
                c.bcd = bool(val & 0x01)
                c.expecting_msb = False
                c.count_loaded = False
                c.latched_value = None
                c.read_msb_next = False
                self.last_warning = None
        elif 0 <= offset <= 2:
            c = self.counters[offset]
            if c.rl_mode == 1:
                c.raw_reload = val
                self._finalize_count(c)
            elif c.rl_mode == 2:
                c.raw_reload = val << 8
                self._finalize_count(c)
            elif c.rl_mode == 3:
                if not c.expecting_msb:
                    c.lsb_buffer = val
                    c.expecting_msb = True
                    c.count_loaded = False
                else:
                    c.raw_reload = (val << 8) | c.lsb_buffer
                    c.expecting_msb = False
                    self._finalize_count(c)
            else:
                c.raw_reload = val
                self._finalize_count(c)
        else:
            raise ValueError(f"Invalid 8253 offset {offset}")

        self.history.append({"op": "WRITE", "offset": offset, "reg": self.register_name(offset), "value": val})

    def read_offset(self, offset: int) -> int:
        if offset == 3:
            return 0xFF
        if not 0 <= offset <= 2:
            raise ValueError(f"Invalid 8253 offset {offset}")
        c = self.counters[offset]
        src = c.latched_value if c.latched_value is not None else c.raw_reload
        if c.rl_mode == 1:
            val = src & 0xFF
            c.latched_value = None
        elif c.rl_mode == 2:
            val = (src >> 8) & 0xFF
            c.latched_value = None
        else:
            if not c.read_msb_next:
                val = src & 0xFF
                c.read_msb_next = True
            else:
                val = (src >> 8) & 0xFF
                c.read_msb_next = False
                c.latched_value = None
        self.history.append({"op": "READ", "offset": offset, "reg": self.register_name(offset), "value": val})
        return val

    def to_dict(self) -> dict[str, Any]:
        addrs = self.port_addresses()
        return {
            "name": self.name,
            "base_addr": self.base_addr,
            "bus_step": self.bus_step,
            "clock_hz": self.clock_hz,
            "ports": {k: f"{v:04X}h" for k, v in addrs.items()},
            "port_nums": addrs,
            "counters": [c.to_dict(self.clock_hz) for c in self.counters],
            "last_warning": self.last_warning,
        }


@dataclass
class PIC8259:
    """Stateful Intel 8259A Programmable Interrupt Controller."""

    base_addr: int = 0x0020
    bus_step: int = 2
    name: str = "8259A PIC"

    init_state: str = "UNINITIALIZED"  # UNINITIALIZED, WAIT_ICW2, WAIT_ICW3, WAIT_ICW4, READY
    icw1: int | None = None
    icw2: int | None = None
    icw3: int | None = None
    icw4: int | None = None

    ltim: bool = False  # False=Edge, True=Level
    sngl: bool = True   # True=Single, False=Cascade
    ic4: bool = False   # True=ICW4 needed
    vector_base: int = 0x00
    sfnm: bool = False
    buffered_mode: str = "Non-Buffered"
    aeoi: bool = False
    upm_8086: bool = True

    imr: int = 0xFF
    irr: int = 0x00
    isr: int = 0x00
    read_register_select: str = "IRR"

    last_ocw2: dict[str, Any] | None = None
    last_interrupt: dict[str, Any] | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def reset(self) -> None:
        self.init_state = "UNINITIALIZED"
        self.icw1 = None
        self.icw2 = None
        self.icw3 = None
        self.icw4 = None
        self.ltim = False
        self.sngl = True
        self.ic4 = False
        self.vector_base = 0x00
        self.sfnm = False
        self.buffered_mode = "Non-Buffered"
        self.aeoi = False
        self.upm_8086 = True
        self.imr = 0xFF
        self.irr = 0x00
        self.isr = 0x00
        self.read_register_select = "IRR"
        self.last_ocw2 = None
        self.last_interrupt = None
        self.history.clear()

    def port_addresses(self) -> dict[str, int]:
        return {
            "a0_0": self.base_addr + 0 * self.bus_step,
            "a0_1": self.base_addr + 1 * self.bus_step,
        }

    def match_offset(self, port: int) -> int | None:
        diff = port - self.base_addr
        if diff < 0 or diff % self.bus_step != 0:
            return None
        offset = diff // self.bus_step
        return offset if offset in (0, 1) else None

    def register_name(self, offset: int) -> str:
        return "A0=0 (ICW1/OCW2/OCW3)" if offset == 0 else "A0=1 (ICW2-4/OCW1)"

    def write_offset(self, offset: int, value: int) -> None:
        val = value & 0xFF
        decoded_cmd = ""
        if offset == 0:
            if val & 0x10:
                # ICW1 (D4 = 1)
                self.icw1 = val
                self.icw2 = None
                self.icw3 = None
                self.icw4 = None
                self.ltim = bool(val & 0x08)
                self.sngl = bool(val & 0x02)
                self.ic4 = bool(val & 0x01)
                self.imr = 0x00
                self.irr = 0x00
                self.isr = 0x00
                self.read_register_select = "IRR"
                self.init_state = "WAIT_ICW2"
                decoded_cmd = "ICW1"
            elif (val & 0x18) == 0x00:
                # OCW2 (D4=0, D3=0)
                eoi = bool(val & 0x20)
                sl = bool(val & 0x40)
                rot = bool(val & 0x80)
                level = val & 0x07
                cleared_bit = None
                if eoi and not sl:
                    # Non-specific EOI (e.g. 20h): clear highest priority (lowest bit) in ISR
                    for bit in range(8):
                        if self.isr & (1 << bit):
                            self.isr &= ~(1 << bit)
                            cleared_bit = bit
                            break
                    decoded_cmd = f"OCW2 Non-Specific EOI (cleared IR{cleared_bit})" if cleared_bit is not None else "OCW2 Non-Specific EOI (ISR empty)"
                elif eoi and sl:
                    # Specific EOI (60h + IR)
                    if self.isr & (1 << level):
                        self.isr &= ~(1 << level)
                        cleared_bit = level
                    decoded_cmd = f"OCW2 Specific EOI IR{level}"
                else:
                    decoded_cmd = f"OCW2 Priority/Rotate ({val:02X}h)"
                self.last_ocw2 = {
                    "word": val,
                    "hex": f"{val:02X}h",
                    "eoi": eoi,
                    "specific": sl,
                    "rotate": rot,
                    "level": level,
                    "cleared_ir": cleared_bit,
                }
            else:
                # OCW3 (D4=0, D3=1)
                rr_ris = val & 0x03
                if rr_ris == 0x02:
                    self.read_register_select = "IRR"
                    decoded_cmd = "OCW3 Read IRR"
                elif rr_ris == 0x03:
                    self.read_register_select = "ISR"
                    decoded_cmd = "OCW3 Read ISR"
                else:
                    decoded_cmd = f"OCW3 ({val:02X}h)"
        elif offset == 1:
            if self.init_state == "WAIT_ICW2":
                self.icw2 = val
                self.vector_base = val & 0xF8
                if not self.sngl:
                    self.init_state = "WAIT_ICW3"
                elif self.ic4:
                    self.init_state = "WAIT_ICW4"
                else:
                    self.init_state = "READY"
                decoded_cmd = f"ICW2 (Base Vector {self.vector_base:02X}h)"
            elif self.init_state == "WAIT_ICW3":
                self.icw3 = val
                self.init_state = "WAIT_ICW4" if self.ic4 else "READY"
                decoded_cmd = f"ICW3 (Cascade {val:02X}h)"
            elif self.init_state == "WAIT_ICW4":
                self.icw4 = val
                self.sfnm = bool(val & 0x10)
                buf_bits = (val >> 2) & 0x03
                if buf_bits in (0, 1):
                    self.buffered_mode = "Non-Buffered"
                elif buf_bits == 2:
                    self.buffered_mode = "Buffered Slave"
                else:
                    self.buffered_mode = "Buffered Master"
                self.aeoi = bool(val & 0x02)
                self.upm_8086 = bool(val & 0x01)
                self.init_state = "READY"
                decoded_cmd = f"ICW4 ({'8086' if self.upm_8086 else '8085'}, {'AEOI' if self.aeoi else 'Normal EOI'})"
            else:
                self.imr = val
                decoded_cmd = f"OCW1 IMR={val:02X}h"
        else:
            raise ValueError(f"Invalid 8259 offset {offset}")

        self.history.append({
            "op": "WRITE",
            "offset": offset,
            "reg": self.register_name(offset),
            "value": val,
            "decoded": decoded_cmd,
        })

    def read_offset(self, offset: int) -> int:
        if offset == 0:
            val = self.isr if self.read_register_select == "ISR" else self.irr
        elif offset == 1:
            val = self.imr
        else:
            raise ValueError(f"Invalid 8259 offset {offset}")
        self.history.append({"op": "READ", "offset": offset, "reg": self.register_name(offset), "value": val})
        return val

    def trigger_ir(self, ir_num: int, cpu_if: bool = True) -> dict[str, Any]:
        """Simulate raising an external interrupt line IR0..IR7."""
        if not 0 <= ir_num <= 7:
            raise ValueError(f"IR line must be 0..7, got {ir_num}")
        bit = 1 << ir_num
        self.irr |= bit

        vector_type = (self.vector_base + ir_num) & 0xFF
        ivt_offset = vector_type * 4

        if self.init_state != "READY":
            res = {
                "ir": ir_num,
                "accepted": False,
                "reason": f"8259A not ready (current init state: {self.init_state})",
                "vector_type": vector_type,
                "vector_hex": f"{vector_type:02X}h",
                "ivt_offset": ivt_offset,
                "ivt_address": f"0000:{ivt_offset:04X}h",
            }
            self.last_interrupt = res
            return res

        if self.imr & bit:
            res = {
                "ir": ir_num,
                "accepted": False,
                "reason": f"IR{ir_num} is masked in IMR (IMR={self.imr:02X}h)",
                "vector_type": vector_type,
                "vector_hex": f"{vector_type:02X}h",
                "ivt_offset": ivt_offset,
                "ivt_address": f"0000:{ivt_offset:04X}h",
            }
            self.last_interrupt = res
            return res

        if not cpu_if:
            res = {
                "ir": ir_num,
                "accepted": False,
                "reason": "CPU Interrupt Flag (IF=0, CLI active); request latched in IRR",
                "vector_type": vector_type,
                "vector_hex": f"{vector_type:02X}h",
                "ivt_offset": ivt_offset,
                "ivt_address": f"0000:{ivt_offset:04X}h",
            }
            self.last_interrupt = res
            return res

        # Check higher or equal priority ISR bits (0 has highest priority)
        higher_or_equal_mask = (1 << (ir_num + 1)) - 1
        if self.isr & higher_or_equal_mask:
            res = {
                "ir": ir_num,
                "accepted": False,
                "reason": f"Higher/equal priority interrupt already in service (ISR={self.isr:02X}h)",
                "vector_type": vector_type,
                "vector_hex": f"{vector_type:02X}h",
                "ivt_offset": ivt_offset,
                "ivt_address": f"0000:{ivt_offset:04X}h",
            }
            self.last_interrupt = res
            return res

        # Accept interrupt: move from IRR -> ISR
        self.irr &= ~bit
        if not self.aeoi:
            self.isr |= bit
        res = {
            "ir": ir_num,
            "accepted": True,
            "reason": "AEOI cleared ISR automatically" if self.aeoi else f"IR{ir_num} acknowledged; ISR bit {ir_num} set (awaiting EOI)",
            "vector_type": vector_type,
            "vector_hex": f"{vector_type:02X}h",
            "ivt_offset": ivt_offset,
            "ivt_offset_hex": f"{ivt_offset:04X}h",
            "ivt_address": f"0000:{ivt_offset:04X}h",
            "aeoi_cleared": self.aeoi,
        }
        self.last_interrupt = res
        return res

    def ivt_table(self) -> list[dict[str, Any]]:
        rows = []
        for ir in range(8):
            vec = (self.vector_base + ir) & 0xFF
            off = vec * 4
            rows.append({
                "ir": f"IR{ir}",
                "ir_num": ir,
                "vector_type": vec,
                "vector_hex": f"{vec:02X}h",
                "ivt_offset": off,
                "ivt_offset_hex": f"{off:04X}h",
                "ivt_address": f"0000:{off:04X}h",
                "masked": bool(self.imr & (1 << ir)),
                "irr": bool(self.irr & (1 << ir)),
                "isr": bool(self.isr & (1 << ir)),
            })
        return rows

    def to_dict(self) -> dict[str, Any]:
        addrs = self.port_addresses()
        return {
            "name": self.name,
            "base_addr": self.base_addr,
            "bus_step": self.bus_step,
            "ports": {k: f"{v:04X}h" for k, v in addrs.items()},
            "port_nums": addrs,
            "init_state": self.init_state,
            "ready": self.init_state == "READY",
            "icw1": self.icw1,
            "icw2": self.icw2,
            "icw3": self.icw3,
            "icw4": self.icw4,
            "trigger_mode": "Level" if self.ltim else "Edge",
            "cascade_mode": "Single" if self.sngl else "Cascade",
            "ic4_required": self.ic4,
            "vector_base": self.vector_base,
            "vector_base_hex": f"{self.vector_base:02X}h",
            "aeoi": self.aeoi,
            "upm_8086": self.upm_8086,
            "sfnm": self.sfnm,
            "buffered_mode": self.buffered_mode,
            "imr": {"value": self.imr, "hex": f"{self.imr:02X}h", "bits": byte_to_bits(self.imr)},
            "irr": {"value": self.irr, "hex": f"{self.irr:02X}h", "bits": byte_to_bits(self.irr)},
            "isr": {"value": self.isr, "hex": f"{self.isr:02X}h", "bits": byte_to_bits(self.isr)},
            "read_register_select": self.read_register_select,
            "last_ocw2": self.last_ocw2,
            "last_interrupt": self.last_interrupt,
            "ivt": self.ivt_table(),
        }


class HardwareBus:
    """Routes 8086 I/O port reads/writes to attached 8255A, 8253, and 8259A chips."""

    def __init__(
        self,
        ppi_base: int = 0x0300,
        ppi_step: int = 2,
        pit_base: int = 0x0310,
        pit_step: int = 2,
        pit_clock_hz: float = 1_000_000.0,
        pic_base: int = 0x0020,
        pic_step: int = 2,
    ) -> None:
        self.ppi = PPI8255(base_addr=ppi_base, bus_step=ppi_step)
        self.pit = PIT8253(base_addr=pit_base, bus_step=pit_step, clock_hz=pit_clock_hz)
        self.pic = PIC8259(base_addr=pic_base, bus_step=pic_step)
        self.last_bus_event: dict[str, Any] = {
            "port": 0,
            "port_hex": "0000h",
            "direction": "IDLE",
            "value": 0,
            "value_hex": "00h",
            "chip_selected": "NONE",
            "chip_id": "none",
            "register_name": "Idle",
            "cs_active": False,
            "address_bits": [0] * 16,
            "a0": 0,
            "bhe_n": 1,
            "mio_n": 1,
        }
        self.io_log: list[dict[str, Any]] = []

    def configure(
        self,
        ppi_base: int | None = None,
        ppi_step: int | None = None,
        pit_base: int | None = None,
        pit_step: int | None = None,
        pit_clock_hz: float | None = None,
        pic_base: int | None = None,
        pic_step: int | None = None,
    ) -> None:
        if ppi_base is not None:
            self.ppi.base_addr = ppi_base
        if ppi_step is not None:
            self.ppi.bus_step = ppi_step
        if pit_base is not None:
            self.pit.base_addr = pit_base
        if pit_step is not None:
            self.pit.bus_step = pit_step
        if pit_clock_hz is not None:
            self.pit.clock_hz = pit_clock_hz
        if pic_base is not None:
            self.pic.base_addr = pic_base
        if pic_step is not None:
            self.pic.bus_step = pic_step

    def reset(self, preserve_inputs: bool = True) -> None:
        pa_in, pb_in, pc_in = self.ppi.port_a_in, self.ppi.port_b_in, self.ppi.port_c_in
        self.ppi.reset()
        if preserve_inputs:
            self.ppi.port_a_in, self.ppi.port_b_in, self.ppi.port_c_in = pa_in, pb_in, pc_in
        self.pit.reset()
        self.pic.reset()
        self.io_log.clear()
        self.last_bus_event = {
            "port": 0,
            "port_hex": "0000h",
            "direction": "IDLE",
            "value": 0,
            "value_hex": "00h",
            "chip_selected": "NONE",
            "chip_id": "none",
            "register_name": "Idle",
            "cs_active": False,
            "address_bits": [0] * 16,
            "a0": 0,
            "bhe_n": 1,
            "mio_n": 1,
        }

    def _build_event(
        self, port: int, direction: str, value: int, chip_id: str, chip_name: str, reg_name: str, cs_active: bool
    ) -> dict[str, Any]:
        port16 = port & 0xFFFF
        a0 = port16 & 1
        # For byte I/O on 8086: even address -> A0=0, BHE#=1; odd address -> A0=1, BHE#=0
        bhe_n = 0 if a0 == 1 else 1
        ev = {
            "port": port16,
            "port_hex": f"{port16:04X}h",
            "direction": direction,
            "value": value & 0xFF,
            "value_hex": f"{value & 0xFF:02X}h",
            "chip_id": chip_id,
            "chip_selected": chip_name,
            "register_name": reg_name,
            "cs_active": cs_active,
            "address_bits": byte_to_bits(port16, 16),
            "a0": a0,
            "bhe_n": bhe_n,
            "mio_n": 0,
        }
        self.last_bus_event = ev
        self.io_log.append(ev)
        if len(self.io_log) > 200:
            self.io_log = self.io_log[-200:]
        return ev

    def write_port(self, port: int, value: int) -> dict[str, Any]:
        port16 = port & 0xFFFF
        val = value & 0xFF
        off = self.ppi.match_offset(port16)
        if off is not None:
            self.ppi.write_offset(off, val)
            return self._build_event(port16, "OUT", val, "ppi", self.ppi.name, self.ppi.register_name(off), True)

        off = self.pit.match_offset(port16)
        if off is not None:
            self.pit.write_offset(off, val)
            return self._build_event(port16, "OUT", val, "pit", self.pit.name, self.pit.register_name(off), True)

        off = self.pic.match_offset(port16)
        if off is not None:
            self.pic.write_offset(off, val)
            return self._build_event(port16, "OUT", val, "pic", self.pic.name, self.pic.register_name(off), True)

        return self._build_event(port16, "OUT", val, "none", "UNMAPPED", "No Chip Selected", False)

    def read_port(self, port: int) -> tuple[int, dict[str, Any]]:
        port16 = port & 0xFFFF
        off = self.ppi.match_offset(port16)
        if off is not None:
            val = self.ppi.read_offset(off)
            return val, self._build_event(port16, "IN", val, "ppi", self.ppi.name, self.ppi.register_name(off), True)

        off = self.pit.match_offset(port16)
        if off is not None:
            val = self.pit.read_offset(off)
            return val, self._build_event(port16, "IN", val, "pit", self.pit.name, self.pit.register_name(off), True)

        off = self.pic.match_offset(port16)
        if off is not None:
            val = self.pic.read_offset(off)
            return val, self._build_event(port16, "IN", val, "pic", self.pic.name, self.pic.register_name(off), True)

        return 0xFF, self._build_event(port16, "IN", 0xFF, "none", "UNMAPPED", "No Chip Selected", False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ppi": self.ppi.to_dict(),
            "pit": self.pit.to_dict(),
            "pic": self.pic.to_dict(),
            "bus": self.last_bus_event,
            "io_log": self.io_log[-30:],
        }
