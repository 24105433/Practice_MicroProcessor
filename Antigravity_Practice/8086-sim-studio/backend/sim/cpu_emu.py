"""
Lightweight step-by-step Intel 8086 assembly + I/O bus interpreter.

Supports standard Intel 8086 / emu8086 / MASM syntax, 16-bit & 8-bit registers,
FLAGS (ZF, CF, SF, OF, IF), stack (PUSH/POP/CALL/RET/IRET), ALU/bit operations,
conditional branches, LOOP, and Port I/O (IN/OUT) directly driving HardwareBus.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from backend.sim.peripherals import HardwareBus


REGS_16 = {"AX", "BX", "CX", "DX", "SI", "DI", "SP", "BP"}
REGS_8_LOW = {"AL": "AX", "BL": "BX", "CL": "CX", "DL": "DX"}
REGS_8_HIGH = {"AH": "AX", "BH": "BX", "CH": "CX", "DH": "DX"}
REGS_8 = set(REGS_8_LOW.keys()) | set(REGS_8_HIGH.keys())
ALL_REGS = REGS_16 | REGS_8

IGNORED_DIRECTIVES = {
    "ORG", ".MODEL", ".STACK", ".CODE", ".DATA", "END", "ASSUME", "ENDS", "SEGMENT",
}


class AssemblyError(Exception):
    """Raised on syntax or runtime assembly errors."""


@dataclass
class ParsedInstruction:
    index: int
    line_no: int
    raw: str
    mnemonic: str
    operands: list[str]


def strip_comment(line: str) -> str:
    in_single = False
    in_double = False
    for i, ch in enumerate(line):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == ";" and not in_single and not in_double:
            return line[:i]
    return line


def split_operands(operand_str: str) -> list[str]:
    if not operand_str.strip():
        return []
    parts: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    for ch in operand_str:
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
        elif ch == "," and not in_single and not in_double:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def parse_number(token: str, symbols: dict[str, int] | None = None) -> int | None:
    """Parse Intel 8086 immediate literals (hex `0306h`, `0x306`, bin `1010b`, dec, char, or EQU symbol)."""
    tok = token.strip()
    if not tok:
        return None
    if symbols and tok.upper() in symbols:
        return symbols[tok.upper()]
    if len(tok) == 3 and ((tok[0] == "'" and tok[2] == "'") or (tok[0] == '"' and tok[2] == '"')):
        return ord(tok[1])

    sign = 1
    if tok[0] in "+-":
        if tok[0] == "-":
            sign = -1
        tok = tok[1:].strip()

    clean = tok.replace("_", "")
    upper = clean.upper()
    try:
        if upper.startswith("0X"):
            return sign * int(upper[2:], 16)
        if upper.endswith("H") and re.fullmatch(r"[0-9A-F]+H", upper):
            return sign * int(upper[:-1], 16)
        if upper.startswith("0B") and re.fullmatch(r"0B[01]+", upper):
            return sign * int(upper[2:], 2)
        if upper.endswith("B") and re.fullmatch(r"[01]+B", upper):
            return sign * int(upper[:-1], 2)
        if re.fullmatch(r"[0-9]+", upper):
            return sign * int(upper, 10)
    except ValueError:
        return None
    return None


@dataclass
class CPU8086:
    """Educational Intel 8086 CPU + I/O bus step-debugger."""

    bus: HardwareBus = field(default_factory=HardwareBus)
    regs: dict[str, int] = field(default_factory=lambda: {
        "AX": 0, "BX": 0, "CX": 0, "DX": 0,
        "SI": 0, "DI": 0, "SP": 0xFFFE, "BP": 0,
    })
    flags: dict[str, int] = field(default_factory=lambda: {
        "ZF": 0, "CF": 0, "SF": 0, "OF": 0, "IF": 1,
    })
    stack_mem: dict[int, int] = field(default_factory=dict)
    memory: dict[int, int] = field(default_factory=dict)

    source: str = ""
    instructions: list[ParsedInstruction] = field(default_factory=list)
    labels: dict[str, int] = field(default_factory=dict)
    symbols: dict[str, int] = field(default_factory=dict)

    ip: int = 0
    halted: bool = False
    cycles: int = 0
    last_instruction: dict[str, Any] | None = None
    last_error: str | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)

    def reset_cpu(self) -> None:
        self.regs = {
            "AX": 0, "BX": 0, "CX": 0, "DX": 0,
            "SI": 0, "DI": 0, "SP": 0xFFFE, "BP": 0,
        }
        self.flags = {"ZF": 0, "CF": 0, "SF": 0, "OF": 0, "IF": 1}
        self.stack_mem.clear()
        self.memory.clear()
        self.ip = 0
        self.halted = False
        self.cycles = 0
        self.last_instruction = None
        self.last_error = None
        self.trace.clear()

    def reset_all(self, preserve_inputs: bool = True) -> None:
        self.reset_cpu()
        self.bus.reset(preserve_inputs=preserve_inputs)

    def load_program(self, code: str, reset_hardware: bool = True, preserve_inputs: bool = True) -> dict[str, Any]:
        self.source = code
        if reset_hardware:
            self.reset_all(preserve_inputs=preserve_inputs)
        else:
            self.reset_cpu()

        self.instructions.clear()
        self.labels.clear()
        self.symbols.clear()

        for line_no, raw_line in enumerate(code.splitlines(), start=1):
            text = strip_comment(raw_line).strip()
            if not text:
                continue

            # Handle EQU definitions: NAME EQU VALUE
            m_equ = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s+EQU\s+(.+)$", text, flags=re.IGNORECASE)
            if m_equ:
                sym_name = m_equ.group(1).upper()
                val = parse_number(m_equ.group(2).strip(), self.symbols)
                if val is None:
                    raise AssemblyError(f"Line {line_no}: Invalid EQU value '{m_equ.group(2).strip()}'")
                self.symbols[sym_name] = val & 0xFFFF
                continue

            # Handle PROC / ENDP labels (e.g., `DELAY PROC` or `DELAY ENDP`)
            m_proc = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s+(PROC|ENDP)\b", text, flags=re.IGNORECASE)
            if m_proc:
                if m_proc.group(2).upper() == "PROC":
                    self.labels[m_proc.group(1).upper()] = len(self.instructions)
                continue

            # Handle label(s) with colon: `LABEL:` or `LABEL: MOV AX, 1`
            while True:
                m_lbl = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:(.*)$", text)
                if not m_lbl:
                    break
                lbl = m_lbl.group(1).upper()
                self.labels[lbl] = len(self.instructions)
                text = m_lbl.group(2).strip()
                if not text:
                    break
            if not text:
                continue

            # Split mnemonic and operands
            parts = text.split(None, 1)
            mnemonic = parts[0].upper()
            if mnemonic in IGNORED_DIRECTIVES or mnemonic.startswith("."):
                continue

            operands = split_operands(parts[1]) if len(parts) > 1 else []
            self.instructions.append(
                ParsedInstruction(
                    index=len(self.instructions),
                    line_no=line_no,
                    raw=raw_line.strip(),
                    mnemonic=mnemonic,
                    operands=operands,
                )
            )

        return {
            "instruction_count": len(self.instructions),
            "labels": self.labels,
            "symbols": self.symbols,
        }

    # --- Register & Operand Helpers ---
    def get_reg(self, name: str) -> int:
        r = name.upper()
        if r in REGS_16:
            return self.regs[r] & 0xFFFF
        if r in REGS_8_LOW:
            return self.regs[REGS_8_LOW[r]] & 0xFF
        if r in REGS_8_HIGH:
            return (self.regs[REGS_8_HIGH[r]] >> 8) & 0xFF
        raise AssemblyError(f"Unknown register: {name}")

    def set_reg(self, name: str, value: int) -> None:
        r = name.upper()
        if r in REGS_16:
            self.regs[r] = value & 0xFFFF
        elif r in REGS_8_LOW:
            parent = REGS_8_LOW[r]
            self.regs[parent] = (self.regs[parent] & 0xFF00) | (value & 0xFF)
        elif r in REGS_8_HIGH:
            parent = REGS_8_HIGH[r]
            self.regs[parent] = (self.regs[parent] & 0x00FF) | ((value & 0xFF) << 8)
        else:
            raise AssemblyError(f"Unknown register: {name}")

    def operand_width(self, op: str) -> int | None:
        u = op.strip().upper()
        if u in REGS_16:
            return 16
        if u in REGS_8:
            return 8
        if u.startswith("BYTE PTR"):
            return 8
        if u.startswith("WORD PTR"):
            return 16
        return None

    def _eval_mem_addr(self, expr: str) -> int:
        inner = expr.strip()
        if inner.startswith("[") and inner.endswith("]"):
            inner = inner[1:-1].strip()
        total = 0
        for token in re.split(r"(?=[+-])", inner):
            t = token.strip()
            if not t:
                continue
            sign = 1
            if t[0] == "+":
                t = t[1:].strip()
            elif t[0] == "-":
                sign = -1
                t = t[1:].strip()
            if t.upper() in ALL_REGS:
                total += sign * self.get_reg(t)
            else:
                num = parse_number(t, self.symbols)
                if num is None:
                    raise AssemblyError(f"Invalid memory operand expression: {expr}")
                total += sign * num
        return total & 0xFFFF

    def _is_mem_operand(self, op: str) -> bool:
        u = op.strip().upper()
        for prefix in ("BYTE PTR", "WORD PTR"):
            if u.startswith(prefix):
                u = u[len(prefix):].strip()
        return u.startswith("[") and u.endswith("]")

    def _strip_ptr(self, op: str) -> str:
        s = op.strip()
        for prefix in ("BYTE PTR", "WORD PTR"):
            if s.upper().startswith(prefix):
                return s[len(prefix):].strip()
        return s

    def read_operand(self, op: str, width: int = 16) -> int:
        u = op.strip().upper()
        if u in ALL_REGS:
            return self.get_reg(u)
        if self._is_mem_operand(op):
            addr = self._eval_mem_addr(self._strip_ptr(op))
            if width == 8:
                return self.memory.get(addr, 0) & 0xFF
            lo = self.memory.get(addr, 0) & 0xFF
            hi = self.memory.get((addr + 1) & 0xFFFF, 0) & 0xFF
            return (hi << 8) | lo
        num = parse_number(op, self.symbols)
        if num is not None:
            return num & (0xFF if width == 8 else 0xFFFF)
        if u in self.labels:
            return self.labels[u]
        raise AssemblyError(f"Cannot resolve operand '{op}'")

    def write_operand(self, op: str, value: int, width: int = 16) -> None:
        u = op.strip().upper()
        if u in ALL_REGS:
            self.set_reg(u, value)
            return
        if self._is_mem_operand(op):
            addr = self._eval_mem_addr(self._strip_ptr(op))
            if width == 8:
                self.memory[addr] = value & 0xFF
            else:
                self.memory[addr] = value & 0xFF
                self.memory[(addr + 1) & 0xFFFF] = (value >> 8) & 0xFF
            return
        raise AssemblyError(f"Cannot write to operand '{op}'")

    # --- Stack Helpers ---
    def push16(self, value: int) -> None:
        sp = (self.regs["SP"] - 2) & 0xFFFF
        self.regs["SP"] = sp
        self.stack_mem[sp] = value & 0xFFFF

    def pop16(self) -> int:
        sp = self.regs["SP"]
        val = self.stack_mem.get(sp, 0) & 0xFFFF
        self.regs["SP"] = (sp + 2) & 0xFFFF
        return val

    def pack_flags(self) -> int:
        return (
            (self.flags["CF"] << 0)
            | (self.flags["ZF"] << 6)
            | (self.flags["SF"] << 7)
            | (self.flags["IF"] << 9)
            | (self.flags["OF"] << 11)
        )

    def unpack_flags(self, val: int) -> None:
        self.flags["CF"] = (val >> 0) & 1
        self.flags["ZF"] = (val >> 6) & 1
        self.flags["SF"] = (val >> 7) & 1
        self.flags["IF"] = (val >> 9) & 1
        self.flags["OF"] = (val >> 11) & 1

    # --- Flag Updates ---
    def _update_sz(self, res: int, width: int) -> None:
        mask = 0xFF if width == 8 else 0xFFFF
        sign_bit = 0x80 if width == 8 else 0x8000
        r = res & mask
        self.flags["ZF"] = 1 if r == 0 else 0
        self.flags["SF"] = 1 if (r & sign_bit) else 0

    def _add_flags(self, a: int, b: int, width: int) -> int:
        mask = 0xFF if width == 8 else 0xFFFF
        sign_bit = 0x80 if width == 8 else 0x8000
        full = (a & mask) + (b & mask)
        res = full & mask
        self.flags["CF"] = 1 if full > mask else 0
        self.flags["OF"] = 1 if (~(a ^ b) & (a ^ res) & sign_bit) else 0
        self._update_sz(res, width)
        return res

    def _sub_flags(self, a: int, b: int, width: int) -> int:
        mask = 0xFF if width == 8 else 0xFFFF
        sign_bit = 0x80 if width == 8 else 0x8000
        a_m = a & mask
        b_m = b & mask
        res = (a_m - b_m) & mask
        self.flags["CF"] = 1 if a_m < b_m else 0
        self.flags["OF"] = 1 if (((a_m ^ b_m) & (a_m ^ res)) & sign_bit) else 0
        self._update_sz(res, width)
        return res

    def _resolve_target(self, label_op: str, line_no: int) -> int:
        key = label_op.strip().upper()
        if key in self.labels:
            return self.labels[key]
        num = parse_number(key, self.symbols)
        if num is not None and 0 <= num <= len(self.instructions):
            return num
        raise AssemblyError(f"Line {line_no}: Unknown jump/call target '{label_op}'")

    def invoke_isr(self, label_name: str) -> dict[str, Any]:
        """Simulate CPU hardware interrupt jump to an ISR label (pushes FLAGS, CS, IP; clears IF)."""
        key = label_name.strip().upper()
        if key not in self.labels:
            raise AssemblyError(f"ISR label '{label_name}' not found")
        self.push16(self.pack_flags())
        self.push16(0x0000)  # CS
        self.push16(self.ip)
        self.flags["IF"] = 0
        self.ip = self.labels[key]
        self.halted = False
        return self.get_state()

    def step(self) -> dict[str, Any]:
        """Execute a single 8086 instruction and return full CPU + Bus + Peripheral state."""
        if self.halted or self.ip >= len(self.instructions):
            self.halted = True
            return self.get_state()

        ins = self.instructions[self.ip]
        mn = ins.mnemonic
        ops = ins.operands
        next_ip = self.ip + 1
        bus_event: dict[str, Any] | None = None

        def require_ops(n: int) -> None:
            if len(ops) != n:
                raise AssemblyError(f"Line {ins.line_no}: {mn} expects {n} operand(s), got {len(ops)}")

        def infer_width(dst: str, src: str | None = None) -> int:
            w = self.operand_width(dst)
            if w is not None:
                return w
            if src is not None:
                w2 = self.operand_width(src)
                if w2 is not None:
                    return w2
            return 16

        try:
            if mn == "NOP":
                pass
            elif mn == "HLT":
                self.halted = True
            elif mn == "CLI":
                self.flags["IF"] = 0
            elif mn == "STI":
                self.flags["IF"] = 1
            elif mn == "MOV":
                require_ops(2)
                w = infer_width(ops[0], ops[1])
                val = self.read_operand(ops[1], w)
                self.write_operand(ops[0], val, w)
            elif mn == "XCHG":
                require_ops(2)
                w = infer_width(ops[0], ops[1])
                v0 = self.read_operand(ops[0], w)
                v1 = self.read_operand(ops[1], w)
                self.write_operand(ops[0], v1, w)
                self.write_operand(ops[1], v0, w)
            elif mn == "PUSH":
                require_ops(1)
                self.push16(self.read_operand(ops[0], 16))
            elif mn == "POP":
                require_ops(1)
                self.write_operand(ops[0], self.pop16(), 16)
            elif mn == "PUSHF":
                self.push16(self.pack_flags())
            elif mn == "POPF":
                self.unpack_flags(self.pop16())
            elif mn == "ADD":
                require_ops(2)
                w = infer_width(ops[0], ops[1])
                res = self._add_flags(self.read_operand(ops[0], w), self.read_operand(ops[1], w), w)
                self.write_operand(ops[0], res, w)
            elif mn == "SUB":
                require_ops(2)
                w = infer_width(ops[0], ops[1])
                res = self._sub_flags(self.read_operand(ops[0], w), self.read_operand(ops[1], w), w)
                self.write_operand(ops[0], res, w)
            elif mn == "CMP":
                require_ops(2)
                w = infer_width(ops[0], ops[1])
                self._sub_flags(self.read_operand(ops[0], w), self.read_operand(ops[1], w), w)
            elif mn == "INC":
                require_ops(1)
                w = infer_width(ops[0])
                old_cf = self.flags["CF"]
                res = self._add_flags(self.read_operand(ops[0], w), 1, w)
                self.flags["CF"] = old_cf  # INC preserves CF on 8086
                self.write_operand(ops[0], res, w)
            elif mn == "DEC":
                require_ops(1)
                w = infer_width(ops[0])
                old_cf = self.flags["CF"]
                res = self._sub_flags(self.read_operand(ops[0], w), 1, w)
                self.flags["CF"] = old_cf  # DEC preserves CF on 8086
                self.write_operand(ops[0], res, w)
            elif mn == "MUL":
                require_ops(1)
                w = infer_width(ops[0])
                v = self.read_operand(ops[0], w)
                if w == 8:
                    prod = self.get_reg("AL") * v
                    self.set_reg("AX", prod)
                    ov = 1 if (prod & 0xFF00) else 0
                else:
                    prod = self.get_reg("AX") * v
                    self.set_reg("AX", prod & 0xFFFF)
                    self.set_reg("DX", (prod >> 16) & 0xFFFF)
                    ov = 1 if (prod >> 16) else 0
                self.flags["CF"] = ov
                self.flags["OF"] = ov
            elif mn == "DIV":
                require_ops(1)
                w = infer_width(ops[0])
                divisor = self.read_operand(ops[0], w)
                if divisor == 0:
                    raise AssemblyError(f"Line {ins.line_no}: Division by zero")
                if w == 8:
                    dividend = self.get_reg("AX")
                    q, r = divmod(dividend, divisor)
                    if q > 0xFF:
                        raise AssemblyError(f"Line {ins.line_no}: 8-bit DIV overflow")
                    self.set_reg("AL", q)
                    self.set_reg("AH", r)
                else:
                    dividend = (self.get_reg("DX") << 16) | self.get_reg("AX")
                    q, r = divmod(dividend, divisor)
                    if q > 0xFFFF:
                        raise AssemblyError(f"Line {ins.line_no}: 16-bit DIV overflow")
                    self.set_reg("AX", q)
                    self.set_reg("DX", r)
            elif mn in ("AND", "OR", "XOR", "TEST"):
                require_ops(2)
                w = infer_width(ops[0], ops[1])
                a = self.read_operand(ops[0], w)
                b = self.read_operand(ops[1], w)
                if mn in ("AND", "TEST"):
                    res = a & b
                elif mn == "OR":
                    res = a | b
                else:
                    res = a ^ b
                self.flags["CF"] = 0
                self.flags["OF"] = 0
                self._update_sz(res, w)
                if mn != "TEST":
                    self.write_operand(ops[0], res, w)
            elif mn == "NOT":
                require_ops(1)
                w = infer_width(ops[0])
                mask = 0xFF if w == 8 else 0xFFFF
                self.write_operand(ops[0], (~self.read_operand(ops[0], w)) & mask, w)
            elif mn == "NEG":
                require_ops(1)
                w = infer_width(ops[0])
                val = self.read_operand(ops[0], w)
                res = self._sub_flags(0, val, w)
                self.flags["CF"] = 0 if val == 0 else 1
                self.write_operand(ops[0], res, w)
            elif mn in ("SHL", "SAL", "SHR", "ROL", "ROR"):
                require_ops(2)
                w = infer_width(ops[0])
                mask = 0xFF if w == 8 else 0xFFFF
                msb = 0x80 if w == 8 else 0x8000
                val = self.read_operand(ops[0], w)
                cnt = self.get_reg("CL") if ops[1].upper() == "CL" else self.read_operand(ops[1], 8)
                cnt &= 0x1F
                for _ in range(cnt):
                    if mn in ("SHL", "SAL"):
                        self.flags["CF"] = 1 if (val & msb) else 0
                        val = (val << 1) & mask
                    elif mn == "SHR":
                        self.flags["CF"] = val & 1
                        val = (val >> 1) & mask
                    elif mn == "ROL":
                        bit = 1 if (val & msb) else 0
                        self.flags["CF"] = bit
                        val = ((val << 1) | bit) & mask
                    elif mn == "ROR":
                        bit = val & 1
                        self.flags["CF"] = bit
                        val = ((val >> 1) | (msb if bit else 0)) & mask
                if cnt > 0 and mn in ("SHL", "SAL", "SHR"):
                    self._update_sz(val, w)
                self.write_operand(ops[0], val, w)
            elif mn == "JMP":
                require_ops(1)
                next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JE", "JZ"):
                require_ops(1)
                if self.flags["ZF"] == 1:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JNE", "JNZ"):
                require_ops(1)
                if self.flags["ZF"] == 0:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JC", "JB", "JNAE"):
                require_ops(1)
                if self.flags["CF"] == 1:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JNC", "JAE", "JNB"):
                require_ops(1)
                if self.flags["CF"] == 0:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JA", "JNBE"):
                require_ops(1)
                if self.flags["CF"] == 0 and self.flags["ZF"] == 0:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JBE", "JNA"):
                require_ops(1)
                if self.flags["CF"] == 1 or self.flags["ZF"] == 1:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JG", "JNLE"):
                require_ops(1)
                if self.flags["ZF"] == 0 and self.flags["SF"] == self.flags["OF"]:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JGE", "JNL"):
                require_ops(1)
                if self.flags["SF"] == self.flags["OF"]:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JL", "JNGE"):
                require_ops(1)
                if self.flags["SF"] != self.flags["OF"]:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("JLE", "JNG"):
                require_ops(1)
                if self.flags["ZF"] == 1 or self.flags["SF"] != self.flags["OF"]:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn == "JS":
                require_ops(1)
                if self.flags["SF"] == 1:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn == "JNS":
                require_ops(1)
                if self.flags["SF"] == 0:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn == "LOOP":
                require_ops(1)
                cx = (self.regs["CX"] - 1) & 0xFFFF
                self.regs["CX"] = cx
                if cx != 0:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("LOOPE", "LOOPZ"):
                require_ops(1)
                cx = (self.regs["CX"] - 1) & 0xFFFF
                self.regs["CX"] = cx
                if cx != 0 and self.flags["ZF"] == 1:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn in ("LOOPNE", "LOOPNZ"):
                require_ops(1)
                cx = (self.regs["CX"] - 1) & 0xFFFF
                self.regs["CX"] = cx
                if cx != 0 and self.flags["ZF"] == 0:
                    next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn == "CALL":
                require_ops(1)
                self.push16(next_ip)
                next_ip = self._resolve_target(ops[0], ins.line_no)
            elif mn == "RET":
                if self.regs["SP"] >= 0xFFFE:
                    self.halted = True
                else:
                    next_ip = self.pop16()
            elif mn == "IRET":
                if self.regs["SP"] <= 0xFFF8:
                    next_ip = self.pop16()
                    _cs = self.pop16()
                    fl = self.pop16()
                    self.unpack_flags(fl)
                else:
                    # Standalone ISR test without pre-pushed interrupt frame
                    self.flags["IF"] = 1
                    self.halted = True
            elif mn == "OUT":
                require_ops(2)
                port_op = ops[0].strip().upper()
                val_op = ops[1].strip().upper()
                port = self.get_reg("DX") if port_op == "DX" else (self.read_operand(ops[0], 16) & 0xFF)
                if val_op == "AL":
                    bus_event = self.bus.write_port(port, self.get_reg("AL"))
                elif val_op == "AX":
                    ax = self.get_reg("AX")
                    self.bus.write_port(port, ax & 0xFF)
                    bus_event = self.bus.write_port((port + 1) & 0xFFFF, (ax >> 8) & 0xFF)
                else:
                    raise AssemblyError(f"Line {ins.line_no}: OUT source must be AL or AX, got '{ops[1]}'")
            elif mn == "IN":
                require_ops(2)
                dst_op = ops[0].strip().upper()
                port_op = ops[1].strip().upper()
                port = self.get_reg("DX") if port_op == "DX" else (self.read_operand(ops[1], 16) & 0xFF)
                if dst_op == "AL":
                    val, bus_event = self.bus.read_port(port)
                    self.set_reg("AL", val)
                elif dst_op == "AX":
                    lo, _ = self.bus.read_port(port)
                    hi, bus_event = self.bus.read_port((port + 1) & 0xFFFF)
                    self.set_reg("AX", (hi << 8) | lo)
                else:
                    raise AssemblyError(f"Line {ins.line_no}: IN destination must be AL or AX, got '{ops[0]}'")
            elif mn == "INT":
                require_ops(1)
                vec = self.read_operand(ops[0], 8)
                if vec == 0x20 or (vec == 0x21 and self.get_reg("AH") == 0x4C):
                    self.halted = True
            else:
                raise AssemblyError(f"Line {ins.line_no}: Unsupported instruction '{mn}'")
        except AssemblyError as exc:
            self.last_error = str(exc)
            self.halted = True
            raise

        self.cycles += 1
        self.ip = next_ip
        if self.ip >= len(self.instructions):
            self.halted = True

        self.last_instruction = {
            "index": ins.index,
            "line_no": ins.line_no,
            "raw": ins.raw,
            "mnemonic": ins.mnemonic,
            "bus_event": bus_event,
        }
        self.trace.append(self.last_instruction)
        if len(self.trace) > 200:
            self.trace = self.trace[-200:]

        return self.get_state()

    def run(self, max_steps: int = 5000) -> dict[str, Any]:
        """Run until HLT, end of program, error, or loop-guard step limit."""
        steps = 0
        stopped_reason = "COMPLETED"
        while not self.halted and self.ip < len(self.instructions):
            if steps >= max_steps:
                stopped_reason = "STEP_LIMIT"
                break
            self.step()
            steps += 1
        state = self.get_state()
        state["run_steps"] = steps
        state["stopped_reason"] = stopped_reason if not self.last_error else "ERROR"
        return state

    def get_state(self) -> dict[str, Any]:
        next_ins = self.instructions[self.ip] if (0 <= self.ip < len(self.instructions) and not self.halted) else None
        stack_preview = []
        sp = self.regs["SP"]
        for offset in range(0, 12, 2):
            addr = (sp + offset) & 0xFFFF
            if addr in self.stack_mem:
                stack_preview.append({"addr": f"{addr:04X}h", "value": f"{self.stack_mem[addr]:04X}h"})

        return {
            "cpu": {
                "regs": {k: v for k, v in self.regs.items()},
                "regs_hex": {k: f"{v:04X}h" for k, v in self.regs.items()},
                "regs8": {
                    "AH": (self.regs["AX"] >> 8) & 0xFF,
                    "AL": self.regs["AX"] & 0xFF,
                    "BH": (self.regs["BX"] >> 8) & 0xFF,
                    "BL": self.regs["BX"] & 0xFF,
                    "CH": (self.regs["CX"] >> 8) & 0xFF,
                    "CL": self.regs["CX"] & 0xFF,
                    "DH": (self.regs["DX"] >> 8) & 0xFF,
                    "DL": self.regs["DX"] & 0xFF,
                },
                "flags": dict(self.flags),
                "ip": self.ip,
                "next_line": next_ins.line_no if next_ins else None,
                "next_raw": next_ins.raw if next_ins else None,
                "halted": self.halted,
                "cycles": self.cycles,
                "last_instruction": self.last_instruction,
                "last_error": self.last_error,
                "stack": stack_preview,
                "instruction_count": len(self.instructions),
            },
            "hardware": self.bus.to_dict(),
        }
