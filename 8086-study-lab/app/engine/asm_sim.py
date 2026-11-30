"""A compact 8086 interpreter (emu8086 / MASM subset) used by the lesson checkers.

It is not cycle accurate and ignores segmentation (flat 64 KB memory), but it
executes the real-mode instructions taught in the course so the checker can
verify *behaviour*: final register values, memory contents, the ordered list of
OUT writes, the IVT entries a program installs, and DOS console output.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

REG16 = ["AX", "CX", "DX", "BX", "SP", "BP", "SI", "DI"]
REG8 = {"AL": ("AX", 0), "AH": ("AX", 8), "BL": ("BX", 0), "BH": ("BX", 8),
        "CL": ("CX", 0), "CH": ("CX", 8), "DL": ("DX", 0), "DH": ("DX", 8)}
SEGS = ["DS", "ES", "SS", "CS"]
DIRECTIVES = {".MODEL", ".DATA", ".CODE", ".STACK", "ORG", "END", "ASSUME", ".8086", ".286", "TITLE", "PAGE",
              "INCLUDE", "NAME", "EXTRN", "PUBLIC", ".STARTUP", ".EXIT", "#MAKE_COM#", "#MAKE_EXE#", "#MAKE_BIN#"}
CODE_BASE = 0x0100
DATA_BASE = 0x1000
STEP_LIMIT = 50000


class SimError(Exception):
    def __init__(self, msg: str, line: int | None = None):
        super().__init__(msg)
        self.line = line


@dataclass
class Instr:
    op: str
    args: list[str]
    line: int
    prefix: str = ""
    text: str = ""


@dataclass
class SimResult:
    regs: dict[str, int]
    flags: dict[str, int]
    mem: bytearray
    outs: list[tuple[int, int, int]]  # (port, value, width-bytes)
    ins: list[int]
    console: str
    halted: str
    steps: int
    labels: dict[str, int]
    vars: dict[str, tuple[int, int]]  # name -> (address, size)
    consts: dict[str, int]
    sti: bool = False
    error: str | None = None
    error_line: int | None = None
    max_push_depth: int = 0
    instructions: list[Instr] = field(default_factory=list)

    def word(self, addr: int) -> int:
        return self.mem[addr & 0xFFFF] | (self.mem[(addr + 1) & 0xFFFF] << 8)

    def byte(self, addr: int) -> int:
        return self.mem[addr & 0xFFFF]

    def var(self, name: str, index: int = 0) -> int | None:
        v = self.vars.get(name.upper())
        if not v:
            return None
        addr, size = v
        return self.word(addr + index * 2) if size == 2 else self.byte(addr + index)

    def reg(self, name: str) -> int:
        name = name.upper()
        if name in REG8:
            r, sh = REG8[name]
            return (self.regs[r] >> sh) & 0xFF
        return self.regs[name]


def strip_comment(line: str) -> str:
    out, q = [], None
    for ch in line:
        if q:
            out.append(ch)
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
            out.append(ch)
        elif ch == ";":
            break
        else:
            out.append(ch)
    return "".join(out).strip()


def split_args(s: str) -> list[str]:
    args, cur, depth, q = [], [], 0, None
    for ch in s:
        if q:
            cur.append(ch)
            if ch == q:
                q = None
            continue
        if ch in "'\"":
            q = ch
        elif ch in "[(":
            depth += 1
        elif ch in "])":
            depth -= 1
        elif ch == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
            continue
        cur.append(ch)
    if "".join(cur).strip():
        args.append("".join(cur).strip())
    return args


NUM_RE = re.compile(r"^(?:[0-9][0-9A-F]*H|[01]+B|[0-9]+D?|0X[0-9A-F]+)$")


def parse_number(tok: str) -> int | None:
    t = tok.strip().upper()
    if not t:
        return None
    if len(t) >= 3 and t[0] == t[-1] and t[0] in "'\"" and len(t) == 3:
        return ord(tok.strip()[1])
    if not NUM_RE.match(t):
        return None
    if t.startswith("0X"):
        return int(t[2:], 16)
    if t.endswith("H"):
        return int(t[:-1], 16)
    if t.endswith("B") and set(t[:-1]) <= {"0", "1"}:
        return int(t[:-1], 2)
    if t.endswith("D"):
        return int(t[:-1])
    return int(t)


class Program:
    def __init__(self, source: str):
        self.source = source
        self.instrs: list[Instr] = []
        self.labels: dict[str, int] = {}  # code label -> instr index
        self.consts: dict[str, int] = {}
        self.vars: dict[str, tuple[int, int]] = {}
        self.data: dict[int, int] = {}
        self._parse()

    def _parse(self) -> None:
        dptr = DATA_BASE
        pending_data: list[tuple[int, str, str, str]] = []
        for no, raw in enumerate(self.source.splitlines(), 1):
            line = strip_comment(raw)
            if not line:
                continue
            # labels (possibly several)
            while True:
                m = re.match(r"^([A-Za-z_@?$][\w@?$]*)\s*:(?!\s*\[)(.*)$", line)
                if not m or m.group(1).upper() in SEGS:
                    break
                self.labels[m.group(1).upper()] = len(self.instrs)
                line = m.group(2).strip()
            if not line:
                continue
            parts = line.split(None, 2)
            head = parts[0].upper()
            second = parts[1].upper() if len(parts) > 1 else ""
            if head in DIRECTIVES or head.startswith("#"):
                continue
            if second in ("SEGMENT", "ENDS") or head in ("ENDS",):
                continue
            if second == "PROC":
                self.labels[head] = len(self.instrs)
                continue
            if second == "ENDP" or head == "ENDP":
                continue
            if second == "EQU" or (second == "=" and len(parts) > 2):
                pending_data.append((no, "EQU", head, parts[2] if len(parts) > 2 else "0"))
                continue
            if head in ("DB", "DW") or second in ("DB", "DW"):
                if head in ("DB", "DW"):
                    name, kind, rest = None, head, line.split(None, 1)[1] if len(line.split(None, 1)) > 1 else "0"
                else:
                    name, kind, rest = head, second, parts[2] if len(parts) > 2 else "0"
                pending_data.append((no, kind, name, rest))
                continue
            prefix = ""
            if head in ("REP", "REPE", "REPZ", "REPNE", "REPNZ", "LOCK"):
                prefix = head
                line = line.split(None, 1)[1] if len(line.split(None, 1)) > 1 else ""
                parts = line.split(None, 1)
                head = parts[0].upper() if parts else "NOP"
            rest = line.split(None, 1)[1] if len(line.split(None, 1)) > 1 else ""
            self.instrs.append(Instr(head, split_args(rest), no, prefix, raw.strip()))
        # constants first (may be referenced by data), then data
        for no, kind, name, rest in pending_data:
            if kind == "EQU":
                try:
                    self.consts[name] = self.eval_const(rest)
                except SimError:
                    raise SimError(f"cannot evaluate EQU '{rest}'", no)
        for no, kind, name, rest in pending_data:
            if kind == "EQU":
                continue
            size = 1 if kind == "DB" else 2
            if name:
                self.vars[name] = (dptr, size)
            for item in split_args(rest):
                dm = re.match(r"^(.+?)\s+DUP\s*\((.*)\)$", item, re.I)
                if dm:
                    count = self.eval_const(dm.group(1))
                    vals = [dm.group(2).strip()] * count
                else:
                    vals = [item]
                for v in vals:
                    v = v.strip()
                    if len(v) >= 2 and v[0] in "'\"" and v[-1] == v[0] and size == 1:
                        for ch in v[1:-1]:
                            self.data[dptr] = ord(ch) & 0xFF
                            dptr += 1
                        continue
                    n = 0 if v == "?" else self.eval_const(v)
                    for i in range(size):
                        self.data[dptr] = (n >> (8 * i)) & 0xFF
                        dptr += 1
                if not split_args(rest):
                    dptr += size

    def eval_const(self, expr: str) -> int:
        expr = expr.strip()
        toks = re.findall(r"'[^']'|\"[^\"]\"|[\w@?$.]+|[+\-*/()]", expr)
        out = []
        for t in toks:
            u = t.upper()
            if u in "+-*/()":
                out.append("//" if u == "/" else u)
                continue
            n = parse_number(t)
            if n is None:
                if u in self.consts:
                    n = self.consts[u]
                elif u in self.vars:
                    n = self.vars[u][0]
                elif u in self.labels:
                    n = CODE_BASE + self.labels[u]
                elif u in ("OFFSET",):
                    continue
                elif u in ("@DATA", "@CODE"):
                    n = 0
                else:
                    raise SimError(f"unknown symbol '{t}'")
            out.append(str(n))
        if not out:
            raise SimError(f"empty expression '{expr}'")
        try:
            return int(eval("".join(out), {"__builtins__": {}}, {})) & 0xFFFFFFFF  # noqa: S307 - digits/operators only
        except Exception as exc:  # pragma: no cover - defensive
            raise SimError(f"bad expression '{expr}'") from exc


class CPU:
    def __init__(self, prog: Program, inputs: dict[int, Any] | None = None):
        self.p = prog
        self.regs = {r: 0 for r in REG16 + SEGS}
        self.regs["SP"] = 0xFFFE
        self.flags = {"CF": 0, "ZF": 0, "SF": 0, "OF": 0, "DF": 0, "IF": 0, "PF": 0}
        self.mem = bytearray(0x10000)
        for a, v in prog.data.items():
            self.mem[a & 0xFFFF] = v
        self.outs: list[tuple[int, int, int]] = []
        self.ins: list[int] = []
        self.console: list[str] = []
        self.inputs = inputs or {}
        self.sti = False
        self.depth = 0
        self.max_depth = 0
        self.calls = 0

    # ---- register helpers
    def get(self, name: str) -> int:
        if name in REG8:
            r, sh = REG8[name]
            return (self.regs[r] >> sh) & 0xFF
        return self.regs[name]

    def set(self, name: str, v: int) -> None:
        if name in REG8:
            r, sh = REG8[name]
            self.regs[r] = (self.regs[r] & ~(0xFF << sh)) | ((v & 0xFF) << sh)
        else:
            self.regs[name] = v & 0xFFFF

    def rd(self, addr: int, size: int) -> int:
        addr &= 0xFFFF
        return self.mem[addr] if size == 1 else self.mem[addr] | (self.mem[(addr + 1) & 0xFFFF] << 8)

    def wr(self, addr: int, size: int, v: int) -> None:
        addr &= 0xFFFF
        self.mem[addr] = v & 0xFF
        if size == 2:
            self.mem[(addr + 1) & 0xFFFF] = (v >> 8) & 0xFF

    # ---- operand decoding
    def operand(self, text: str) -> dict[str, Any]:
        t = text.strip()
        u = t.upper()
        size = None
        m = re.match(r"^(BYTE|WORD)\s+PTR\s+(.*)$", u)
        if m:
            size = 1 if m.group(1) == "BYTE" else 2
            t = t[m.end(1):].strip()[3:].strip()
            u = t.upper()
        m = re.match(r"^(ES|DS|SS|CS)\s*:\s*(.*)$", u)
        if m:
            t = t[m.start(2):]
            u = t.upper()
        if u in REG8:
            return {"kind": "reg", "name": u, "size": 1}
        if u in REG16 or u in SEGS:
            return {"kind": "reg", "name": u, "size": 2}
        if "[" in u or self._is_var_expr(u):
            addr, vsize = self.ea(u)
            return {"kind": "mem", "addr": addr, "size": size or vsize}
        u2 = re.sub(r"^OFFSET\s+", "", u)
        return {"kind": "imm", "value": self.p.eval_const(u2), "size": size}

    def _is_var_expr(self, u: str) -> bool:
        head = re.match(r"^([A-Z_@?$][\w@?$]*)", u)
        return bool(head and head.group(1) in self.p.vars)

    def ea(self, u: str) -> tuple[int, int | None]:
        expr = u.replace("[", "+").replace("]", "").strip("+ ")
        addr, vsize = 0, None
        sign = 1
        for tok in re.findall(r"[+\-]|[^+\-\s]+", expr):
            if tok == "+":
                sign = 1
                continue
            if tok == "-":
                sign = -1
                continue
            if tok in ("BX", "SI", "DI", "BP"):
                addr += sign * self.regs[tok]
            elif tok in self.p.vars:
                a, s = self.p.vars[tok]
                addr += sign * a
                vsize = vsize or s
            else:
                addr += sign * self.p.eval_const(tok)
            sign = 1
        return addr & 0xFFFF, vsize

    def read(self, op: dict[str, Any], size: int) -> int:
        if op["kind"] == "reg":
            return self.get(op["name"])
        if op["kind"] == "mem":
            return self.rd(op["addr"], size)
        return op["value"] & (0xFF if size == 1 else 0xFFFF)

    def write(self, op: dict[str, Any], size: int, v: int) -> None:
        if op["kind"] == "reg":
            self.set(op["name"], v)
        elif op["kind"] == "mem":
            self.wr(op["addr"], size, v)
        else:
            raise SimError("cannot write to an immediate value")

    # ---- flags
    def szp(self, res: int, size: int) -> None:
        bits = 8 * size
        res &= (1 << bits) - 1
        self.flags["ZF"] = int(res == 0)
        self.flags["SF"] = (res >> (bits - 1)) & 1
        self.flags["PF"] = int(bin(res & 0xFF).count("1") % 2 == 0)

    def add(self, a, b, size, carry=0):
        bits = 8 * size
        mask = (1 << bits) - 1
        r = a + b + carry
        self.flags["CF"] = int(r > mask)
        sa, sb, sr = a >> (bits - 1) & 1, b >> (bits - 1) & 1, (r >> (bits - 1)) & 1
        self.flags["OF"] = int(sa == sb and sr != sa)
        self.szp(r, size)
        return r & mask

    def sub(self, a, b, size, borrow=0):
        bits = 8 * size
        mask = (1 << bits) - 1
        r = a - b - borrow
        self.flags["CF"] = int(r < 0)
        sa, sb, sr = a >> (bits - 1) & 1, b >> (bits - 1) & 1, ((r & mask) >> (bits - 1)) & 1
        self.flags["OF"] = int(sa != sb and sr != sa)
        self.szp(r, size)
        return r & mask

    def logic(self, r, size):
        self.flags["CF"] = self.flags["OF"] = 0
        self.szp(r, size)
        return r & ((1 << (8 * size)) - 1)

    def push(self, v):
        self.regs["SP"] = (self.regs["SP"] - 2) & 0xFFFF
        self.wr(self.regs["SP"], 2, v)
        self.depth += 1
        self.max_depth = max(self.max_depth, self.depth)

    def pop(self):
        v = self.rd(self.regs["SP"], 2)
        self.regs["SP"] = (self.regs["SP"] + 2) & 0xFFFF
        self.depth -= 1
        return v

    def signed(self, v, size):
        bits = 8 * size
        return v - (1 << bits) if v >> (bits - 1) & 1 else v

    # ---- conditions
    def cond(self, op: str) -> bool:
        f = self.flags
        table = {
            "JE": f["ZF"], "JZ": f["ZF"], "JNE": not f["ZF"], "JNZ": not f["ZF"],
            "JC": f["CF"], "JB": f["CF"], "JNAE": f["CF"], "JNC": not f["CF"], "JAE": not f["CF"], "JNB": not f["CF"],
            "JA": not f["CF"] and not f["ZF"], "JNBE": not f["CF"] and not f["ZF"],
            "JBE": f["CF"] or f["ZF"], "JNA": f["CF"] or f["ZF"],
            "JG": not f["ZF"] and f["SF"] == f["OF"], "JNLE": not f["ZF"] and f["SF"] == f["OF"],
            "JGE": f["SF"] == f["OF"], "JNL": f["SF"] == f["OF"],
            "JL": f["SF"] != f["OF"], "JNGE": f["SF"] != f["OF"],
            "JLE": f["ZF"] or f["SF"] != f["OF"], "JNG": f["ZF"] or f["SF"] != f["OF"],
            "JS": f["SF"], "JNS": not f["SF"], "JO": f["OF"], "JNO": not f["OF"],
            "JP": f["PF"], "JPE": f["PF"], "JNP": not f["PF"], "JPO": not f["PF"],
        }
        return bool(table[op])

    def target(self, arg: str) -> int:
        u = arg.upper().replace("SHORT ", "").replace("NEAR PTR ", "").replace("NEAR ", "").strip()
        if u == "$":
            return -2  # jump to self
        if u not in self.p.labels:
            raise SimError(f"unknown label '{arg}'")
        return self.p.labels[u]

    # ---- main loop
    def run(self, max_steps=STEP_LIMIT, entry: str | None = None) -> str:
        pc, steps = 0, 0
        self.isr_mode = False
        if entry:
            if entry.upper() not in self.p.labels:
                raise SimError(f"label '{entry}' not found")
            pc = self.p.labels[entry.upper()]
            for v in (0x0202, 0x0000, 0xFFF0):  # FLAGS, CS, IP pushed by the CPU on an interrupt
                self.push(v)
            self.isr_mode = True
        n = len(self.p.instrs)
        while True:
            if pc >= n:
                return "end of program"
            if steps >= max_steps:
                return "step limit (endless loop)"
            ins = self.p.instrs[pc]
            steps += 1
            self.steps = steps
            try:
                nxt = self.exec(ins, pc)
            except SimError as e:
                if e.line is None:
                    e.line = ins.line
                raise
            except (KeyError, ValueError, IndexError) as e:
                raise SimError(f"cannot execute '{ins.text}' ({e})", ins.line) from e
            if isinstance(nxt, str):
                return nxt
            pc = nxt

    def exec(self, ins: Instr, pc: int):  # noqa: C901 - instruction dispatcher
        op, a = ins.op, ins.args
        nxt = pc + 1

        def two():
            if len(a) != 2:
                raise SimError(f"{op} needs two operands")
            d, s = self.operand(a[0]), self.operand(a[1])
            size = d.get("size") or s.get("size") or 2
            if d["kind"] == "reg" and s["kind"] == "reg" and d["size"] != s["size"]:
                raise SimError(f"operand size mismatch in '{ins.text}'")
            return d, s, size

        if op in ("NOP", "CLI", "STI", "CLD", "STD", "CLC", "STC", "CMC", "WAIT"):
            if op == "STI":
                self.flags["IF"] = 1
                self.sti = True
            elif op == "CLI":
                self.flags["IF"] = 0
            elif op == "CLD":
                self.flags["DF"] = 0
            elif op == "STD":
                self.flags["DF"] = 1
            elif op == "CLC":
                self.flags["CF"] = 0
            elif op == "STC":
                self.flags["CF"] = 1
            elif op == "CMC":
                self.flags["CF"] ^= 1
            return nxt
        if op == "MOV":
            d, s, size = two()
            if d["kind"] == "imm":
                raise SimError("destination cannot be an immediate")
            if d["kind"] == "mem" and s["kind"] == "mem":
                raise SimError("MOV cannot copy memory to memory directly (use a register)")
            if d["kind"] == "reg" and d["name"] in SEGS and s["kind"] == "imm" and s["value"] != 0 and \
                    not a[1].upper().startswith("@"):
                raise SimError("cannot MOV an immediate into a segment register (load AX first)")
            self.write(d, size, self.read(s, size))
            return nxt
        if op == "XCHG":
            d, s, size = two()
            x, y = self.read(d, size), self.read(s, size)
            self.write(d, size, y)
            self.write(s, size, x)
            return nxt
        if op == "LEA":
            d = self.operand(a[0])
            u = a[1].upper()
            addr, _ = self.ea(re.sub(r"^(BYTE|WORD)\s+PTR\s+", "", u))
            self.set(d["name"], addr)
            return nxt
        if op in ("ADD", "ADC", "SUB", "SBB", "CMP", "AND", "OR", "XOR", "TEST"):
            d, s, size = two()
            x, y = self.read(d, size), self.read(s, size)
            if op == "ADD":
                r = self.add(x, y, size)
            elif op == "ADC":
                r = self.add(x, y, size, self.flags["CF"])
            elif op in ("SUB", "CMP"):
                r = self.sub(x, y, size)
            elif op == "SBB":
                r = self.sub(x, y, size, self.flags["CF"])
            elif op in ("AND", "TEST"):
                r = self.logic(x & y, size)
            elif op == "OR":
                r = self.logic(x | y, size)
            else:
                r = self.logic(x ^ y, size)
            if op not in ("CMP", "TEST"):
                self.write(d, size, r)
            return nxt
        if op in ("INC", "DEC", "NOT", "NEG"):
            d = self.operand(a[0])
            size = d.get("size") or 2
            x = self.read(d, size)
            if op in ("INC", "DEC"):
                cf = self.flags["CF"]
                r = self.add(x, 1, size) if op == "INC" else self.sub(x, 1, size)
                self.flags["CF"] = cf
            elif op == "NOT":
                r = ~x & ((1 << 8 * size) - 1)
            else:
                r = self.sub(0, x, size)
                self.flags["CF"] = int(x != 0)
            self.write(d, size, r)
            return nxt
        if op in ("SHL", "SAL", "SHR", "SAR", "ROL", "ROR", "RCL", "RCR"):
            d = self.operand(a[0])
            size = d.get("size") or 2
            cnt = self.get("CL") if len(a) > 1 and a[1].strip().upper() == "CL" else \
                (self.p.eval_const(a[1]) if len(a) > 1 else 1)
            bits = 8 * size
            mask = (1 << bits) - 1
            x = self.read(d, size)
            for _ in range(cnt & 0x1F):
                msb, lsb = (x >> (bits - 1)) & 1, x & 1
                if op in ("SHL", "SAL"):
                    self.flags["CF"], x = msb, (x << 1) & mask
                elif op == "SHR":
                    self.flags["CF"], x = lsb, x >> 1
                elif op == "SAR":
                    self.flags["CF"], x = lsb, (x >> 1) | (msb << (bits - 1))
                elif op == "ROL":
                    x = ((x << 1) | msb) & mask
                    self.flags["CF"] = msb
                elif op == "ROR":
                    x = (x >> 1) | (lsb << (bits - 1))
                    self.flags["CF"] = lsb
                elif op == "RCL":
                    x, self.flags["CF"] = ((x << 1) | self.flags["CF"]) & mask, msb
                else:
                    x, self.flags["CF"] = (x >> 1) | (self.flags["CF"] << (bits - 1)), lsb
            if op in ("SHL", "SAL", "SHR", "SAR") and cnt:
                self.szp(x, size)
            self.write(d, size, x)
            return nxt
        if op in ("MUL", "IMUL", "DIV", "IDIV"):
            s = self.operand(a[0])
            size = s.get("size") or 2
            v = self.read(s, size)
            if op in ("MUL", "IMUL"):
                if size == 1:
                    x, y = (self.get("AL"), v) if op == "MUL" else (self.signed(self.get("AL"), 1), self.signed(v, 1))
                    r = (x * y) & 0xFFFF
                    self.set("AX", r)
                    hi = r >> 8
                    self.flags["CF"] = self.flags["OF"] = int(hi != 0) if op == "MUL" else \
                        int(self.signed(r, 2) != self.signed(r & 0xFF, 1))
                else:
                    x, y = (self.get("AX"), v) if op == "MUL" else (self.signed(self.get("AX"), 2), self.signed(v, 2))
                    r = (x * y) & 0xFFFFFFFF
                    self.set("AX", r & 0xFFFF)
                    self.set("DX", r >> 16)
                    self.flags["CF"] = self.flags["OF"] = int((r >> 16) != 0) if op == "MUL" else \
                        int(self.signed(r & 0xFFFF, 2) != (r if r < 1 << 31 else r - (1 << 32)))
                return nxt
            if v == 0:
                raise SimError("divide by zero (INT 0)")
            if size == 1:
                num = self.get("AX")
                if op == "IDIV":
                    num, v = self.signed(num, 2), self.signed(v, 1)
                    q, r = int(num / v), num - int(num / v) * v
                else:
                    q, r = divmod(num, v)
                if not (-128 <= q <= 255):
                    raise SimError("divide overflow (quotient does not fit in AL)")
                self.set("AL", q)
                self.set("AH", r)
            else:
                num = (self.get("DX") << 16) | self.get("AX")
                if op == "IDIV":
                    num = num - (1 << 32) if num >> 31 else num
                    v = self.signed(v, 2)
                    q, r = int(num / v), num - int(num / v) * v
                else:
                    q, r = divmod(num, v)
                if not (-32768 <= q <= 0xFFFF):
                    raise SimError("divide overflow (quotient does not fit in AX - did you clear DX?)")
                self.set("AX", q)
                self.set("DX", r)
            return nxt
        if op == "CBW":
            self.set("AX", self.signed(self.get("AL"), 1))
            return nxt
        if op == "CWD":
            self.set("DX", 0xFFFF if self.get("AX") >> 15 else 0)
            return nxt
        if op == "PUSH":
            s = self.operand(a[0])
            self.push(self.read(s, 2))
            return nxt
        if op == "POP":
            if self.depth <= 0:
                raise SimError("POP with an empty stack (unbalanced PUSH/POP)")
            self.write(self.operand(a[0]), 2, self.pop())
            return nxt
        if op == "PUSHF":
            self.push(sum(v << i for i, v in enumerate(self.flags.values())))
            return nxt
        if op == "POPF":
            v = self.pop()
            for i, k in enumerate(self.flags):
                self.flags[k] = (v >> i) & 1
            return nxt
        if op == "JMP":
            t = self.target(a[0])
            return "halt loop (JMP $)" if t == -2 or t == pc else t
        if op in ("JCXZ",):
            return self.target(a[0]) if self.get("CX") == 0 else nxt
        if op.startswith("J"):
            if op not in ("JE", "JZ", "JNE", "JNZ", "JC", "JB", "JNAE", "JNC", "JAE", "JNB", "JA", "JNBE", "JBE",
                          "JNA", "JG", "JNLE", "JGE", "JNL", "JL", "JNGE", "JLE", "JNG", "JS", "JNS", "JO", "JNO",
                          "JP", "JPE", "JNP", "JPO"):
                raise SimError(f"unsupported jump '{op}'")
            return self.target(a[0]) if self.cond(op) else nxt
        if op in ("LOOP", "LOOPE", "LOOPZ", "LOOPNE", "LOOPNZ"):
            cx = (self.get("CX") - 1) & 0xFFFF
            self.set("CX", cx)
            ok = cx != 0
            if op in ("LOOPE", "LOOPZ"):
                ok = ok and self.flags["ZF"]
            elif op in ("LOOPNE", "LOOPNZ"):
                ok = ok and not self.flags["ZF"]
            return self.target(a[0]) if ok else nxt
        if op == "CALL":
            self.calls += 1
            self.push(CODE_BASE + nxt)
            return self.target(a[0])
        if op in ("RET", "RETN"):
            if self.calls == 0:
                if getattr(self, "isr_mode", False):
                    raise SimError("RET inside an interrupt handler: an ISR must end with IRET")
                if self.depth > 0:
                    raise SimError(f"RET with {self.depth} word(s) still on the stack: every PUSH needs a POP")
                return "RET to OS"
            self.calls -= 1
            target = self.pop() - CODE_BASE
            if not 0 <= target <= len(self.p.instrs):
                raise SimError("RET popped a data value instead of a return address: PUSH/POP are unbalanced")
            return target
        if op == "IRET":
            if getattr(self, "isr_mode", False):
                if self.depth != 3:
                    raise SimError(f"stack is not balanced at IRET ({self.depth - 3:+d} words): every PUSH needs a POP")
                return "IRET"
            if self.depth < 3:
                return "IRET"
            ip = self.pop() - CODE_BASE
            self.pop()
            self.pop()
            if not 0 <= ip <= len(self.p.instrs):
                raise SimError("IRET popped an invalid return address")
            return ip
        if op == "HLT":
            return "HLT"
        if op == "INT":
            n = self.p.eval_const(a[0])
            if n == 0x20:
                return "INT 20h"
            if n == 0x21:
                ah = self.get("AH")
                if ah == 0x4C:
                    return "INT 21h/4Ch"
                if ah == 0x02:
                    self.console.append(chr(self.get("DL")))
                elif ah == 0x09:
                    addr = self.get("DX")
                    for _ in range(4096):
                        ch = self.mem[addr & 0xFFFF]
                        if ch == ord("$"):
                            break
                        self.console.append(chr(ch))
                        addr += 1
                elif ah in (0x01, 0x07, 0x08):
                    self.set("AL", 0x0D)
            return nxt
        if op in ("OUT", "IN"):
            if op == "OUT":
                port_t, src = a[0], a[1]
            else:
                src, port_t = a[0], a[1]
            src_u = src.strip().upper()
            if src_u not in ("AL", "AX"):
                raise SimError(f"{op} only works with AL or AX")
            if port_t.strip().upper() == "DX":
                port = self.get("DX")
            else:
                port = self.p.eval_const(port_t)
                if port > 0xFF:
                    raise SimError(f"port {port:X}h is above 0FFh: load it into DX and use {op} with DX")
            width = 1 if src_u == "AL" else 2
            if op == "OUT":
                self.outs.append((port, self.get(src_u), width))
            else:
                self.ins.append(port)
                feed = self.inputs.get(port, 0)
                if isinstance(feed, list):
                    val = feed.pop(0) if feed else 0
                else:
                    val = feed
                self.set(src_u, val)
            return nxt
        if op in ("MOVSB", "MOVSW", "LODSB", "LODSW", "STOSB", "STOSW", "CMPSB", "CMPSW", "SCASB", "SCASW"):
            size = 1 if op.endswith("B") else 2
            step = -size if self.flags["DF"] else size
            rep = ins.prefix
            while True:
                if rep and self.get("CX") == 0:
                    break
                kind = op[:4]
                if kind == "MOVS":
                    self.wr(self.regs["DI"], size, self.rd(self.regs["SI"], size))
                    self.regs["SI"] = (self.regs["SI"] + step) & 0xFFFF
                    self.regs["DI"] = (self.regs["DI"] + step) & 0xFFFF
                elif kind == "LODS":
                    self.set("AL" if size == 1 else "AX", self.rd(self.regs["SI"], size))
                    self.regs["SI"] = (self.regs["SI"] + step) & 0xFFFF
                elif kind == "STOS":
                    self.wr(self.regs["DI"], size, self.get("AL" if size == 1 else "AX"))
                    self.regs["DI"] = (self.regs["DI"] + step) & 0xFFFF
                elif kind == "CMPS":
                    self.sub(self.rd(self.regs["SI"], size), self.rd(self.regs["DI"], size), size)
                    self.regs["SI"] = (self.regs["SI"] + step) & 0xFFFF
                    self.regs["DI"] = (self.regs["DI"] + step) & 0xFFFF
                else:
                    self.sub(self.get("AL" if size == 1 else "AX"), self.rd(self.regs["DI"], size), size)
                    self.regs["DI"] = (self.regs["DI"] + step) & 0xFFFF
                if not rep:
                    break
                self.set("CX", self.get("CX") - 1)
                if rep in ("REPE", "REPZ") and not self.flags["ZF"]:
                    break
                if rep in ("REPNE", "REPNZ") and self.flags["ZF"]:
                    break
            return nxt
        raise SimError(f"instruction '{op}' is not supported by the checker")


def run(source: str, inputs: dict[int, Any] | None = None, max_steps: int = STEP_LIMIT,
        entry: str | None = None) -> SimResult:
    prog = None
    try:
        prog = Program(source)
        cpu = CPU(prog, inputs)
        cpu.steps = 0
        halted = cpu.run(max_steps, entry)
        error, eline = None, None
    except SimError as e:
        if prog is None:
            return SimResult({r: 0 for r in REG16 + SEGS}, {}, bytearray(0x10000), [], [], "", "error", 0, {}, {}, {},
                             error=str(e), error_line=e.line)
        halted, error, eline = "error", str(e), e.line
    return SimResult(dict(cpu.regs), dict(cpu.flags), cpu.mem, cpu.outs, cpu.ins, "".join(cpu.console), halted,
                     getattr(cpu, "steps", 0), {k: CODE_BASE + v for k, v in prog.labels.items()}, dict(prog.vars),
                     dict(prog.consts), cpu.sti, error, eline, cpu.max_depth, prog.instrs)
