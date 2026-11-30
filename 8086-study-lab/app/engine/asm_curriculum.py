"""30-lesson 8086 assembly course (emu8086 / MASM syntax) with automatic checkers.

Each checker combines static rules (required / forbidden instructions) with a
run of the program on the built-in 8086 interpreter (app/engine/asm_sim.py):
final registers, variables, ordered OUT writes, IVT entries and the ISR itself.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import asm_sim

TRACKS = {
    1: "Registers, MOV, XCHG & Basic Data Movement",
    2: "Addressing Modes & Memory Access",
    3: "Arithmetic, Logic, Shifts & CPU Flags",
    4: "Jumps, Loops, Arrays & String Ops",
    5: "Stack, Procedures & Software Interrupts",
    6: "Port I/O & 8255 PPI Programming",
    7: "8253 PIT Delays, Waveforms & LSB/MSB Loading",
    8: "8259 PIC Init Sequence, IVT Setup, ISRs & EOI",
}


def _o(port: int, value: int | None, note: str = "") -> tuple[int, int | None, str]:
    return (port, value, note)


LESSONS: list[dict[str, Any]] = [
    # ------------------------------------------------------------------ TRACK 1
    {
        "id": "t1-1", "track": 1, "title": "Registers & MOV",
        "concept": """The 8086 has four 16-bit **general-purpose registers**: `AX` (accumulator), `BX` (base), `CX` (count) and `DX` (data). Each splits into two 8-bit halves: `AX = AH:AL`, `BX = BH:BL`, and so on.

`MOV dest, src` copies `src` into `dest`. The source can be an immediate number, a register or memory. Both operands must be the **same size** (`MOV AL, BX` is illegal).

Hex constants that start with a letter need a leading 0: write `0FFh`, not `FFh`.""",
        "task": "Load AX = 1234h, BX = 00FFh and CL = 07h. Then copy AX into DX.",
        "starter": "ORG 100h\n\n; TODO: load AX, BX and CL, then copy AX into DX\n\nRET\n",
        "hints": ["Immediate loads look like `MOV AX, 1234h`.",
                  "CL is the low byte of CX: `MOV CL, 7`.",
                  "Register-to-register copy: `MOV DX, AX`."],
        "solution": "ORG 100h\n\nMOV AX, 1234h   ; immediate -> 16-bit register\nMOV BX, 00FFh\nMOV CL, 07h     ; 8-bit half of CX\nMOV DX, AX      ; register -> register\n\nRET\n",
        "checks": {"regs": {"AX": 0x1234, "BX": 0x00FF, "CL": 0x07, "DX": 0x1234},
                   "require": [(r"\bMOV\s+DX\s*,\s*AX\b", "Copy AX into DX with `MOV DX, AX` (register to register).")]},
    },
    {
        "id": "t1-2", "track": 1, "title": "8-bit Halves: AH and AL",
        "concept": """Writing to `AH` changes only bits 15-8 of `AX`; writing to `AL` changes only bits 7-0. So `MOV AH, 12h` followed by `MOV AL, 34h` leaves `AX = 1234h`.

This matters for I/O: `OUT` sends `AL`, and a 16-bit count for the 8253 is sent as `AL` (low byte) and then `AH` (high byte).""",
        "task": "Build AX = 1234h using only 8-bit MOVs into AH and AL. Then build BX = 3412h by copying AL into BH and AH into BL.",
        "starter": "ORG 100h\n\n; TODO: AH = 12h, AL = 34h\n; TODO: BH <- AL, BL <- AH\n\nRET\n",
        "hints": ["`MOV AH, 12h` and `MOV AL, 34h`.", "`MOV BH, AL` puts 34h in the high byte of BX."],
        "solution": "ORG 100h\n\nMOV AH, 12h\nMOV AL, 34h     ; AX = 1234h\nMOV BH, AL      ; BH = 34h\nMOV BL, AH      ; BL = 12h -> BX = 3412h\n\nRET\n",
        "checks": {"regs": {"AX": 0x1234, "BX": 0x3412},
                   "require": [(r"\bMOV\s+AH\s*,", "Load AH directly (`MOV AH, 12h`)."),
                               (r"\bMOV\s+BH\s*,\s*AL\b", "Copy AL into BH."),
                               (r"\bMOV\s+BL\s*,\s*AH\b", "Copy AH into BL.")],
                   "forbid": [(r"\bMOV\s+[AB]X\s*,\s*[0-9]", "Build the values with 8-bit moves, not a 16-bit immediate.")]},
    },
    {
        "id": "t1-3", "track": 1, "title": "Swapping with XCHG",
        "concept": """`XCHG a, b` swaps two operands in one instruction (register-register or register-memory). Without it you need a third register as temporary storage.

`XCHG` does not change any flags.""",
        "task": "Load AX = 1111h and BX = 2222h, then swap them with a single XCHG.",
        "starter": "ORG 100h\n\nMOV AX, 1111h\nMOV BX, 2222h\n; TODO: swap AX and BX\n\nRET\n",
        "hints": ["`XCHG AX, BX`"],
        "solution": "ORG 100h\n\nMOV AX, 1111h\nMOV BX, 2222h\nXCHG AX, BX     ; AX = 2222h, BX = 1111h\n\nRET\n",
        "checks": {"regs": {"AX": 0x2222, "BX": 0x1111},
                   "require": [(r"\bXCHG\b", "Use the XCHG instruction.")]},
    },
    {
        "id": "t1-4", "track": 1, "title": "Variables (DB/DW) & Memory MOV",
        "concept": """`DB` reserves bytes, `DW` reserves 16-bit words. `?` means uninitialised.

```asm
num1   DW 0ABCDh
result DW ?
```

The 8086 **cannot move memory to memory** in one `MOV`. Go through a register: `MOV AX, num1` then `MOV result, AX`.""",
        "task": "Copy the word variable NUM1 into RESULT.",
        "starter": "ORG 100h\n\n; TODO: copy NUM1 into RESULT\n\nRET\n\nnum1   DW 0ABCDh\nresult DW ?\n",
        "hints": ["A direct `MOV result, num1` is illegal (memory to memory).", "Use AX as the go-between."],
        "solution": "ORG 100h\n\nMOV AX, num1     ; memory -> register\nMOV result, AX   ; register -> memory\n\nRET\n\nnum1   DW 0ABCDh\nresult DW ?\n",
        "checks": {"vars": {"RESULT": 0xABCD}},
    },
    # ------------------------------------------------------------------ TRACK 2
    {
        "id": "t2-1", "track": 2, "title": "Register-Indirect & Displacement",
        "concept": """In **register-indirect** addressing a register holds the address: `MOV AL, [BX]`. Only `BX`, `SI`, `DI` and `BP` may be used inside brackets on the 8086.

Add a **displacement** to reach a later element: `MOV AL, [BX+2]` reads the byte 2 past the address in BX.

`MOV BX, OFFSET arr` loads the address of `arr` (not its contents).""",
        "task": "ARR holds 10h, 20h, 30h, 40h. Point BX at ARR and load the third element (30h) into AL using [BX+displacement].",
        "starter": "ORG 100h\n\n; TODO: BX = address of arr, AL = arr[2]\n\nRET\n\narr DB 10h, 20h, 30h, 40h\n",
        "hints": ["`MOV BX, OFFSET arr`", "The third element is at offset 2: `MOV AL, [BX+2]`."],
        "solution": "ORG 100h\n\nMOV BX, OFFSET arr  ; BX = address of arr\nMOV AL, [BX+2]      ; third byte\n\nRET\n\narr DB 10h, 20h, 30h, 40h\n",
        "checks": {"regs": {"AL": 0x30},
                   "require": [(r"\[\s*BX", "Read through BX: `[BX+2]`.")]},
    },
    {
        "id": "t2-2", "track": 2, "title": "Indexed Addressing on Word Arrays",
        "concept": """Indexed addressing uses `SI` or `DI`: `MOV AX, table[SI]` (same as `[table+SI]`).

For **word** arrays each element is 2 bytes, so element *n* is at byte offset `2*n`. The 4th element (index 3) is at offset 6.""",
        "task": "TABLE holds the words 100h, 200h, 300h, 400h. Use SI to load the 4th element into AX.",
        "starter": "ORG 100h\n\n; TODO: SI = byte offset of element 3, AX = table[SI]\n\nRET\n\ntable DW 100h, 200h, 300h, 400h\n",
        "hints": ["Index 3 x 2 bytes = 6.", "`MOV SI, 6` then `MOV AX, table[SI]`."],
        "solution": "ORG 100h\n\nMOV SI, 6          ; 3 * 2 bytes per word\nMOV AX, table[SI]  ; AX = 400h\n\nRET\n\ntable DW 100h, 200h, 300h, 400h\n",
        "checks": {"regs": {"AX": 0x0400}, "require": [(r"\bSI\b", "Use SI as the index register.")]},
    },
    {
        "id": "t2-3", "track": 2, "title": "LEA and Copying Between Buffers",
        "concept": """`LEA SI, src` (Load Effective Address) puts the *address* of `src` in SI, exactly like `MOV SI, OFFSET src`. LEA can also compute addresses such as `LEA SI, [BX+4]`.

Point `SI` at the source and `DI` at the destination, then move bytes through `AL`.""",
        "task": "Copy the first three bytes of SRC ('CPU') into DST using LEA SI / LEA DI and [SI]/[DI] moves (no loop needed yet).",
        "starter": "ORG 100h\n\n; TODO: LEA SI, src / LEA DI, dst, then copy 3 bytes\n\nRET\n\nsrc DB 'CPU'\ndst DB 3 DUP(?)\n",
        "hints": ["`MOV AL, [SI]` then `MOV [DI], AL`.", "Advance with `INC SI` and `INC DI`, or use `[SI+1]`, `[DI+1]`."],
        "solution": "ORG 100h\n\nLEA SI, src\nLEA DI, dst\nMOV AL, [SI]\nMOV [DI], AL\nMOV AL, [SI+1]\nMOV [DI+1], AL\nMOV AL, [SI+2]\nMOV [DI+2], AL\n\nRET\n\nsrc DB 'CPU'\ndst DB 3 DUP(?)\n",
        "checks": {"bytes": {"DST": [ord("C"), ord("P"), ord("U")]},
                   "require": [(r"\bLEA\s+SI\b", "Load SI with `LEA SI, src`."), (r"\bLEA\s+DI\b", "Load DI with `LEA DI, dst`.")]},
    },
    # ------------------------------------------------------------------ TRACK 3
    {
        "id": "t3-1", "track": 3, "title": "ADD, ADC & the Carry Flag",
        "concept": """`ADD` sets **CF** when an unsigned result does not fit (carry out of the top bit). `ADC dest, src` adds `src + CF`, which is how multi-word sums propagate the carry.

`MOV` never changes flags, so you can load a register between `ADD` and `ADC` safely.""",
        "task": "Add the words A (8000h) and B (9000h). Store the low 16 bits in SUM and the carry (0 or 1) in the byte CARRY using ADC.",
        "starter": "ORG 100h\n\n; TODO: SUM = A + B, CARRY = carry out\n\nRET\n\na     DW 8000h\nb     DW 9000h\nsum   DW ?\ncarry DB ?\n",
        "hints": ["`MOV AX, a` / `ADD AX, b` / `MOV sum, AX`.", "Then `MOV AL, 0` / `ADC AL, 0` captures CF."],
        "solution": "ORG 100h\n\nMOV AX, a\nADD AX, b       ; 8000h + 9000h = 1_1000h -> CF = 1\nMOV sum, AX\nMOV AL, 0       ; MOV does not touch CF\nADC AL, 0       ; AL = 0 + 0 + CF\nMOV carry, AL\n\nRET\n\na     DW 8000h\nb     DW 9000h\nsum   DW ?\ncarry DB ?\n",
        "checks": {"vars": {"SUM": 0x1000, "CARRY": 1}, "require": [(r"\bADC\b", "Capture the carry with ADC.")]},
    },
    {
        "id": "t3-2", "track": 3, "title": "MUL & DIV",
        "concept": """`MUL src8` computes `AX = AL * src`. `MUL src16` computes `DX:AX = AX * src`.

`DIV src16` divides the 32-bit `DX:AX` by `src`: quotient in `AX`, remainder in `DX`. **Clear DX first** or you will divide a huge number and get a divide overflow. `DIV src8` divides `AX`: quotient `AL`, remainder `AH`.

Neither instruction takes an immediate operand.""",
        "task": "Compute 25 x 40 with an 8-bit MUL and store the product in PROD. Then divide 1000 by 7 with a 16-bit DIV, leaving the quotient in AX and the remainder in DX.",
        "starter": "ORG 100h\n\n; TODO: PROD = 25 * 40\n; TODO: AX = 1000 / 7, DX = 1000 MOD 7\n\nRET\n\nprod DW ?\n",
        "hints": ["`MOV AL, 25` / `MOV BL, 40` / `MUL BL` -> AX = 1000.",
                  "`MOV DX, 0` / `MOV BX, 7` / `DIV BX`."],
        "solution": "ORG 100h\n\nMOV AL, 25\nMOV BL, 40\nMUL BL          ; AX = 1000 (03E8h)\nMOV prod, AX\nMOV DX, 0       ; DX:AX = 1000\nMOV BX, 7\nDIV BX          ; AX = 142, DX = 6\n\nRET\n\nprod DW ?\n",
        "checks": {"vars": {"PROD": 1000}, "regs": {"AX": 142, "DX": 6},
                   "require": [(r"\bMUL\b", "Use MUL."), (r"\bDIV\b", "Use DIV.")]},
    },
    {
        "id": "t3-3", "track": 3, "title": "AND, OR, XOR Bit Masks",
        "concept": """- `AND` with 0 **clears** bits: `AND AL, 0Fh` keeps only the low nibble.
- `OR` with 1 **sets** bits: `OR AL, 80h` forces bit 7 high.
- `XOR` with 1 **toggles** bits: `XOR AL, 0FFh` inverts all eight bits.

These are how you read one switch or drive one LED on a port.""",
        "task": "Start with AL = 0B5h. Put AL AND 0Fh into BL, AL OR 0Fh into BH, and AL XOR 0FFh into CL. Do not change AL.",
        "starter": "ORG 100h\n\nMOV AL, 0B5h\n; TODO: BL = AL AND 0Fh\n; TODO: BH = AL OR 0Fh\n; TODO: CL = AL XOR 0FFh\n\nRET\n",
        "hints": ["Copy first: `MOV BL, AL` then `AND BL, 0Fh`.", "B5h = 1011 0101b."],
        "solution": "ORG 100h\n\nMOV AL, 0B5h\nMOV BL, AL\nAND BL, 0Fh     ; 05h\nMOV BH, AL\nOR  BH, 0Fh     ; BFh\nMOV CL, AL\nXOR CL, 0FFh    ; 4Ah\n\nRET\n",
        "checks": {"regs": {"AL": 0xB5, "BL": 0x05, "BH": 0xBF, "CL": 0x4A},
                   "require": [(r"\bAND\b", "Use AND."), (r"\bOR\b", "Use OR."), (r"\bXOR\b", "Use XOR.")]},
    },
    {
        "id": "t3-4", "track": 3, "title": "Shifts & Rotates",
        "concept": """`SHL` shifts left (x2 per bit), `SHR` shifts right (unsigned /2), `ROL`/`ROR` rotate (the bit that falls off re-enters on the other side and is copied to CF).

**8086 rule:** a shift count other than 1 must be in `CL`:

```asm
MOV CL, 4
SHL AL, CL      ; legal on 8086
SHL AL, 4       ; illegal on the 8086 (80186+ only)
```""",
        "task": "Multiply AL = 03h by 16 with SHL (result 30h). Shift BL = 80h right by 7 (result 01h). Rotate DL = 81h left by 1 (result 03h, CF = 1).",
        "starter": "ORG 100h\n\nMOV AL, 03h\nMOV BL, 80h\nMOV DL, 81h\n; TODO: shifts and rotate\n\nRET\n",
        "hints": ["Put the count in CL for SHL AL by 4 and SHR BL by 7.", "`ROL DL, 1` is allowed with an immediate 1."],
        "solution": "ORG 100h\n\nMOV AL, 03h\nMOV BL, 80h\nMOV DL, 81h\nMOV CL, 4\nSHL AL, CL      ; 03h * 16 = 30h\nMOV CL, 7\nSHR BL, CL      ; 80h >> 7 = 01h\nROL DL, 1       ; 1000 0001 -> 0000 0011, CF = 1\n\nRET\n",
        "checks": {"regs": {"AL": 0x30, "BL": 0x01, "DL": 0x03}, "flags": {"CF": 1},
                   "require": [(r"\bSHL\b", "Use SHL."), (r"\bSHR\b", "Use SHR."), (r"\bROL\b", "Use ROL.")],
                   "forbid": [(r"\b(SHL|SHR|SAL|SAR|ROL|ROR|RCL|RCR)\s+\w+\s*,\s*([2-9]|1[0-9])\b",
                               "On the 8086 a shift/rotate count above 1 must be in CL.")]},
    },
    # ------------------------------------------------------------------ TRACK 4
    {
        "id": "t4-1", "track": 4, "title": "CMP & Conditional Jumps",
        "concept": """`CMP a, b` computes `a - b`, sets the flags and throws the result away. Follow it with a conditional jump:

| Unsigned | Signed | Meaning |
|---|---|---|
| `JA` | `JG` | a > b |
| `JAE` | `JGE` | a >= b |
| `JB` | `JL` | a < b |
| `JE` | `JE` | a = b |""",
        "task": "Store the larger of the bytes NUM_A (37) and NUM_B (58) in MAX.",
        "starter": "ORG 100h\n\n; TODO: MAX = larger of num_a and num_b\n\nRET\n\nnum_a DB 37\nnum_b DB 58\nmax   DB ?\n",
        "hints": ["Load num_a into AL and `CMP AL, num_b`.", "If AL is already bigger (`JAE`), skip the line that loads num_b."],
        "solution": "ORG 100h\n\nMOV AL, num_a\nCMP AL, num_b\nJAE store       ; AL >= num_b -> keep it\nMOV AL, num_b\nstore:\nMOV max, AL\n\nRET\n\nnum_a DB 37\nnum_b DB 58\nmax   DB ?\n",
        "checks": {"vars": {"MAX": 58}, "require": [(r"\bCMP\b", "Compare with CMP."),
                                                    (r"\bJ(N?[ABGLEZ]E?|N[ABGL]E?)\b", "Use a conditional jump.")]},
    },
    {
        "id": "t4-2", "track": 4, "title": "LOOP: Summing an Array",
        "concept": """`LOOP label` decrements `CX` and jumps if `CX != 0`. Load CX with the element count before the loop.

A typical array loop: point SI at the array, add `[SI]`, `INC SI`, `LOOP`.""",
        "task": "Sum the five bytes in ARR (3, 7, 12, 20, 8) into the word SUM using LOOP.",
        "starter": "ORG 100h\n\n; TODO: SUM = sum of arr using LOOP\n\nRET\n\narr DB 3, 7, 12, 20, 8\nsum DW ?\n",
        "hints": ["Clear AX, set CX = 5, SI = OFFSET arr.",
                  "Bytes go into a word sum: `ADD AL, [SI]` then `ADC AH, 0`, or load each byte into BL and `ADD AX, BX` with BH = 0."],
        "solution": "ORG 100h\n\nXOR AX, AX\nXOR BH, BH\nMOV CX, 5\nLEA SI, arr\nnext:\nMOV BL, [SI]\nADD AX, BX\nINC SI\nLOOP next\nMOV sum, AX      ; 50\n\nRET\n\narr DB 3, 7, 12, 20, 8\nsum DW ?\n",
        "checks": {"vars": {"SUM": 50}, "require": [(r"\bLOOP\b", "Use the LOOP instruction.")]},
    },
    {
        "id": "t4-3", "track": 4, "title": "Counting with Conditions",
        "concept": """Combine a loop with a compare to count matches. For unsigned bytes use `JA` / `JBE`; for signed use `JG` / `JLE`.

```asm
CMP AL, 50
JBE skip        ; not greater -> skip the count
INC count
skip:
```""",
        "task": "Count how many of the 10 unsigned bytes in DATA are greater than 50 and store the count in COUNT.",
        "starter": "ORG 100h\n\n; TODO: COUNT = number of bytes > 50\n\nRET\n\ndata  DB 12, 75, 50, 99, 3, 51, 60, 49, 100, 7\ncount DB 0\n",
        "hints": ["CX = 10, SI = OFFSET data, BL = 0 as the counter.", "50 itself is not greater than 50."],
        "solution": "ORG 100h\n\nMOV CX, 10\nLEA SI, data\nXOR BL, BL\nscan:\nMOV AL, [SI]\nCMP AL, 50\nJBE skip\nINC BL\nskip:\nINC SI\nLOOP scan\nMOV count, BL    ; 5\n\nRET\n\ndata  DB 12, 75, 50, 99, 3, 51, 60, 49, 100, 7\ncount DB 0\n",
        "checks": {"vars": {"COUNT": 5}, "require": [(r"\bCMP\b", "Use CMP inside the loop.")]},
    },
    {
        "id": "t4-4", "track": 4, "title": "String Instructions: REP MOVSB",
        "concept": """String instructions use `DS:SI` as the source and `ES:DI` as the destination and step both automatically: **forward** when DF = 0 (`CLD`), backward when DF = 1 (`STD`).

`REP MOVSB` repeats `MOVSB` CX times. Others: `LODSB` (AL <- [SI]), `STOSB` ([DI] <- AL), `CMPSB`, `SCASB`.""",
        "task": "Copy the 5-byte string SRC ('MICRO') to DST with CLD and REP MOVSB.",
        "starter": "ORG 100h\n\n; TODO: copy src to dst with REP MOVSB\n\nRET\n\nsrc DB 'MICRO'\ndst DB 5 DUP(?)\n",
        "hints": ["`CLD` first, so SI and DI count up.", "`LEA SI, src` / `LEA DI, dst` / `MOV CX, 5` / `REP MOVSB`."],
        "solution": "ORG 100h\n\nCLD             ; forward\nLEA SI, src\nLEA DI, dst\nMOV CX, 5\nREP MOVSB\n\nRET\n\nsrc DB 'MICRO'\ndst DB 5 DUP(?)\n",
        "checks": {"bytes": {"DST": [ord(c) for c in "MICRO"]},
                   "require": [(r"\bREP\s+MOVSB\b", "Use `REP MOVSB`."), (r"\bCLD\b", "Clear the direction flag with CLD.")]},
    },
    # ------------------------------------------------------------------ TRACK 5
    {
        "id": "t5-1", "track": 5, "title": "PUSH & POP",
        "concept": """The stack grows **down**: `PUSH` subtracts 2 from SP and stores a word; `POP` reads a word and adds 2.

It is last-in, first-out, so restore registers in **reverse** order:

```asm
PUSH AX
PUSH BX
...
POP BX
POP AX
```""",
        "task": "With AX = 1111h and BX = 2222h, save both on the stack, clear both registers, then restore them.",
        "starter": "ORG 100h\n\nMOV AX, 1111h\nMOV BX, 2222h\n; TODO: save AX and BX\nMOV AX, 0\nMOV BX, 0\n; TODO: restore them\n\nRET\n",
        "hints": ["`PUSH AX` / `PUSH BX` before the clears.", "`POP BX` / `POP AX` afterwards (reverse order)."],
        "solution": "ORG 100h\n\nMOV AX, 1111h\nMOV BX, 2222h\nPUSH AX\nPUSH BX\nMOV AX, 0\nMOV BX, 0\nPOP BX          ; reverse order\nPOP AX\n\nRET\n",
        "checks": {"regs": {"AX": 0x1111, "BX": 0x2222}, "balanced": True,
                   "require": [(r"\bPUSH\b", "Save with PUSH."), (r"\bPOP\b", "Restore with POP.")]},
    },
    {
        "id": "t5-2", "track": 5, "title": "Procedures: CALL & RET",
        "concept": """A procedure is a labelled block ending in `RET`:

```asm
square PROC
    MUL AL          ; AX = AL * AL
    RET
square ENDP
```

`CALL square` pushes the return address and jumps; `RET` pops it. Parameters are usually passed in registers.""",
        "task": "Write a procedure SQUARE that returns AL*AL in AX. Call it with AL = 12 and store the result in RESULT.",
        "starter": "ORG 100h\n\nMOV AL, 12\n; TODO: CALL square, store AX in result\nRET\n\n; TODO: square PROC ... ENDP\n\nresult DW ?\n",
        "hints": ["Inside the procedure: `MUL AL` then `RET`.", "After the CALL: `MOV result, AX`."],
        "solution": "ORG 100h\n\nMOV AL, 12\nCALL square\nMOV result, AX  ; 144 = 0090h\nRET\n\nsquare PROC\n    MUL AL      ; AX = AL * AL\n    RET\nsquare ENDP\n\nresult DW ?\n",
        "checks": {"vars": {"RESULT": 144}, "require": [(r"\bCALL\b", "Call the procedure with CALL."),
                                                        (r"\bPROC\b", "Declare the procedure with PROC/ENDP.")]},
    },
    {
        "id": "t5-3", "track": 5, "title": "Software Interrupts: INT 21h",
        "concept": """`INT n` calls the routine whose address is in IVT entry *n* (at `n*4`). DOS services use `INT 21h` with the function number in `AH`:

| AH | Service |
|---|---|
| 02h | print character in DL |
| 09h | print `$`-terminated string at DS:DX |
| 4Ch | exit to DOS (AL = return code) |""",
        "task": "Print the message `8086 OK` with INT 21h function 09h, then exit with function 4Ch.",
        "starter": "ORG 100h\n\n; TODO: print msg, then exit\n\nmsg DB '8086 OK$'\n",
        "hints": ["`MOV AH, 09h` / `MOV DX, OFFSET msg` / `INT 21h`.", "`MOV AH, 4Ch` / `INT 21h`."],
        "solution": "ORG 100h\n\nMOV AH, 09h\nMOV DX, OFFSET msg\nINT 21h         ; print string\nMOV AH, 4Ch\nINT 21h         ; exit\n\nmsg DB '8086 OK$'\n",
        "checks": {"console": "8086 OK", "halted": "INT 21h/4Ch",
                   "require": [(r"\bINT\s+21H\b", "Call DOS with INT 21h.")]},
    },
    # ------------------------------------------------------------------ TRACK 6
    {
        "id": "t6-1", "track": 6, "title": "IN / OUT and the DX Rule",
        "concept": """`OUT port, AL` writes AL to an I/O port; `IN AL, port` reads one.

- Port <= `0FFh`: the port number can be written directly: `OUT 80h, AL`.
- Port > `0FFh`: put the address in **DX**: `MOV DX, 0F00h` / `OUT DX, AL`.

Only `AL` (byte) or `AX` (word) can be used as the data register.""",
        "task": "Write 55h to port 80h (direct form), write 0AAh to port 0F00h (DX form), then read port 81h into AL.",
        "starter": "ORG 100h\n\n; TODO: OUT 55h -> port 80h\n; TODO: OUT 0AAh -> port 0F00h (needs DX)\n; TODO: IN AL from port 81h\n\nRET\n",
        "hints": ["`MOV AL, 55h` / `OUT 80h, AL`.", "`MOV DX, 0F00h` / `MOV AL, 0AAh` / `OUT DX, AL`.", "`IN AL, 81h`."],
        "solution": "ORG 100h\n\nMOV AL, 55h\nOUT 80h, AL     ; 8-bit port: direct\nMOV DX, 0F00h   ; 16-bit port: via DX\nMOV AL, 0AAh\nOUT DX, AL\nIN  AL, 81h\n\nRET\n",
        "checks": {"outs": [[_o(0x80, 0x55, "55h to port 80h"), _o(0xF00, 0xAA, "0AAh to port 0F00h via DX")]],
                   "ins": [0x81]},
    },
    {
        "id": "t6-2", "track": 6, "title": "8255 Mode 0 Init & LED Output",
        "concept": """The 8255 occupies 4 addresses (chip A1A0 = 00 Port A, 01 Port B, 10 Port C, 11 Control). In this lesson it sits at **80h-83h** on an 8-bit bus.

Program the **mode-set word** to the control register first. `80h` = 1000 0000b: D7 = 1 (mode set), Group A/B mode 0, every port an output.

```asm
MOV AL, 80h
OUT 83h, AL     ; control register
```""",
        "task": "Configure the 8255 (80h-83h) with all ports as mode 0 outputs, then turn on all LEDs on Port A (0FFh) and turn off all LEDs on Port B (00h).",
        "starter": "ORG 100h\n\nPORTA EQU 80h\nPORTB EQU 81h\nPORTC EQU 82h\nCTRL  EQU 83h\n\n; TODO: mode set, then write Port A and Port B\n\nRET\n",
        "hints": ["Control word for all outputs, mode 0: 80h.", "Write the control word BEFORE using the ports."],
        "solution": "ORG 100h\n\nPORTA EQU 80h\nPORTB EQU 81h\nPORTC EQU 82h\nCTRL  EQU 83h\n\nMOV AL, 80h     ; mode set: A, B, C outputs, mode 0\nOUT CTRL, AL\nMOV AL, 0FFh\nOUT PORTA, AL   ; all Port A LEDs on\nMOV AL, 00h\nOUT PORTB, AL   ; all Port B LEDs off\n\nRET\n",
        "checks": {"outs": [[_o(0x83, 0x80, "mode-set word 80h to the control register 83h"),
                             _o(0x80, 0xFF, "0FFh to Port A (80h)"), _o(0x81, 0x00, "00h to Port B (81h)")]]},
    },
    {
        "id": "t6-3", "track": 6, "title": "8255: Switches In, LEDs Out",
        "concept": """Mode-set bits: D4 = Port A, D3 = PC upper, D1 = Port B, D0 = PC lower (**1 = input**, 0 = output).

Port A input, everything else output, mode 0: `1001 0000b = 90h`.

Then read the switches with `IN AL, PORTA`, process, and `OUT PORTB, AL`.""",
        "task": "8255 at 80h-83h. Make Port A an input (switches) and Ports B and C outputs. Read Port A, invert the value (NOT), and write it to Port B.",
        "starter": "ORG 100h\n\nPORTA EQU 80h\nPORTB EQU 81h\nCTRL  EQU 83h\n\n; TODO: control word, read switches, invert, show on LEDs\n\nRET\n",
        "hints": ["Control word = 90h.", "`IN AL, PORTA` / `NOT AL` / `OUT PORTB, AL`."],
        "solution": "ORG 100h\n\nPORTA EQU 80h\nPORTB EQU 81h\nCTRL  EQU 83h\n\nMOV AL, 90h     ; A = input, B and C = output, mode 0\nOUT CTRL, AL\nIN  AL, PORTA   ; read switches\nNOT AL\nOUT PORTB, AL   ; inverted pattern to LEDs\n\nRET\n",
        "checks": {"inputs": {0x80: 0x0F},
                   "outs": [[_o(0x83, 0x90, "control word 90h (Port A in, B and C out)"),
                             _o(0x81, 0xF0, "inverted switches to Port B (switches = 0Fh -> 0F0h)")]],
                   "ins": [0x80], "require": [(r"\bNOT\b", "Invert with NOT.")]},
    },
    {
        "id": "t6-4", "track": 6, "title": "8255 BSR Mode on a 16-bit Port",
        "concept": """**BSR** (Bit Set/Reset) words have D7 = 0 and change one Port C bit: D3-D1 = bit number, D0 = 1 set / 0 reset.

- Set PC4: `0000 1001b = 09h`
- Reset PC4: `0000 1000b = 08h`

BSR words go to the **control register**, never to Port C. This 8255 is on the 8086 even bank at **0F00h, 0F02h, 0F04h, 0F06h** (step +2), so you must use DX.""",
        "task": "8255 at 0F00h/0F02h/0F04h/0F06h. Program mode 0 all outputs (80h), then pulse PC4: set it with BSR, then reset it with BSR.",
        "starter": "ORG 100h\n\nCTRL EQU 0F06h\n\n; TODO: mode set, BSR set PC4, BSR reset PC4\n\nRET\n",
        "hints": ["Control register is 0F06h, above 0FFh, so `MOV DX, CTRL`.", "Write 80h, then 09h, then 08h to the same DX."],
        "solution": "ORG 100h\n\nCTRL EQU 0F06h\n\nMOV DX, CTRL\nMOV AL, 80h     ; all outputs\nOUT DX, AL\nMOV AL, 09h     ; BSR: set PC4\nOUT DX, AL\nMOV AL, 08h     ; BSR: reset PC4\nOUT DX, AL\n\nRET\n",
        "checks": {"outs": [[_o(0xF06, 0x80, "mode-set 80h to 0F06h"), _o(0xF06, 0x09, "BSR 09h (set PC4) to 0F06h"),
                             _o(0xF06, 0x08, "BSR 08h (reset PC4) to 0F06h")]],
                   "require": [(r"\bOUT\s+DX\b", "Use `OUT DX, AL` for a port above 0FFh.")]},
    },
    # ------------------------------------------------------------------ TRACK 7
    {
        "id": "t7-1", "track": 7, "title": "8253 Mode 3 Square Wave",
        "concept": """8253 control word: `SC1 SC0 | RL1 RL0 | M2 M1 M0 | BCD`.

For a square wave: count `N = f_clk / f_out`. With CLK0 = 2 MHz and 1 kHz out, N = 2000 = **07D0h**, too big for 8 bits, so RL = 11 (LSB then MSB).

Counter 0, RL = 11, Mode 3, binary: `00 11 011 0 = 36h`.

```asm
MOV AL, 36h
OUT CTRL, AL
MOV AL, 0D0h    ; LSB first
OUT CNT0, AL
MOV AL, 07h     ; then MSB
OUT CNT0, AL
```""",
        "task": "8253 at 40h-43h, CLK0 = 2 MHz. Program Counter 0 for a 1 kHz square wave (mode 3, binary).",
        "starter": "ORG 100h\n\nCNT0 EQU 40h\nCTRL EQU 43h\n\n; TODO: control word, then the count LSB then MSB\n\nRET\n",
        "hints": ["N = 2 000 000 / 1000 = 2000 = 07D0h.", "Control word 36h. Write D0h, then 07h, both to CNT0.",
                  "Tip: `MOV AX, 2000` / `OUT CNT0, AL` / `MOV AL, AH` / `OUT CNT0, AL`."],
        "solution": "ORG 100h\n\nCNT0 EQU 40h\nCTRL EQU 43h\n\nMOV AL, 36h     ; C0, LSB/MSB, mode 3, binary\nOUT CTRL, AL\nMOV AX, 2000    ; N = 2 MHz / 1 kHz\nOUT CNT0, AL    ; LSB (D0h)\nMOV AL, AH\nOUT CNT0, AL    ; MSB (07h)\n\nRET\n",
        "checks": {"outs": [[_o(0x43, 0x36, "control word 36h to 43h"), _o(0x40, 0xD0, "LSB D0h to Counter 0"),
                             _o(0x40, 0x07, "MSB 07h to Counter 0 (after the LSB)")]]},
    },
    {
        "id": "t7-2", "track": 7, "title": "8-bit Count: LSB Only",
        "concept": """If N <= 255 you can load just the LSB: RL = 01.

CLK1 = 100 kHz, 1 kHz rate generator -> N = 100 = **64h**.

Counter 1, RL = 01, Mode 2, binary: `01 01 010 0 = 54h`. Write exactly **one** byte to the counter. A second byte would be taken as the start of a new count.""",
        "task": "8253 at 40h-43h, CLK1 = 100 kHz. Program Counter 1 as a 1 kHz rate generator (mode 2) using an LSB-only load.",
        "starter": "ORG 100h\n\nCNT1 EQU 41h\nCTRL EQU 43h\n\n; TODO\n\nRET\n",
        "hints": ["N = 100 = 64h, fits in 8 bits.", "Control word 54h; then one OUT of 64h to 41h."],
        "solution": "ORG 100h\n\nCNT1 EQU 41h\nCTRL EQU 43h\n\nMOV AL, 54h     ; C1, LSB only, mode 2, binary\nOUT CTRL, AL\nMOV AL, 64h     ; N = 100\nOUT CNT1, AL\n\nRET\n",
        "checks": {"outs": [[_o(0x43, 0x54, "control word 54h"), _o(0x41, 0x64, "count 64h to Counter 1")]],
                   "port_writes": {0x41: 1}},
    },
    {
        "id": "t7-3", "track": 7, "title": "BCD Counting",
        "concept": """With D0 = 1 the counter counts in **BCD**: each nibble is a decimal digit, max 9999 (10000 loaded as 0000h).

N = 5000 decimal is loaded as **5000h** (LSB 00h, MSB 50h). Counter 2, RL = 11, Mode 3, BCD: `10 11 011 1 = B7h`.""",
        "task": "8253 at 40h-43h. Program Counter 2 for mode 3 with a BCD count of 5000.",
        "starter": "ORG 100h\n\nCNT2 EQU 42h\nCTRL EQU 43h\n\n; TODO\n\nRET\n",
        "hints": ["Control word 0B7h (hex starting with a letter needs a leading 0).", "LSB 00h, then MSB 50h, to 42h."],
        "solution": "ORG 100h\n\nCNT2 EQU 42h\nCTRL EQU 43h\n\nMOV AL, 0B7h    ; C2, LSB/MSB, mode 3, BCD\nOUT CTRL, AL\nMOV AL, 00h     ; BCD 5000 -> 5000h, LSB\nOUT CNT2, AL\nMOV AL, 50h     ; MSB\nOUT CNT2, AL\n\nRET\n",
        "checks": {"outs": [[_o(0x43, 0xB7, "control word 0B7h"), _o(0x42, 0x00, "LSB 00h to Counter 2"),
                             _o(0x42, 0x50, "MSB 50h to Counter 2")]]},
    },
    {
        "id": "t7-4", "track": 7, "title": "Two Counters on 16-bit Ports",
        "concept": """On an 8086 even bank the 8253 registers are 2 apart: Counter 0 = 0F10h, Counter 1 = 0F12h, Counter 2 = 0F14h, Control = 0F16h. All are above 0FFh, so use **DX**.

Counters can be **cascaded**: OUT0 drives CLK1, so the total division is N0 x N1. Each counter gets its own control word and count.""",
        "task": "8253 at 0F10h-0F16h (even bank). Counter 0: mode 2, binary, N = 1000. Counter 1: mode 3, binary, N = 500. Use LSB-then-MSB loads.",
        "starter": "ORG 100h\n\nCNT0 EQU 0F10h\nCNT1 EQU 0F12h\nCTRL EQU 0F16h\n\n; TODO\n\nRET\n",
        "hints": ["C0 control 34h, N = 1000 = 03E8h.", "C1 control 76h, N = 500 = 01F4h.", "Reload DX for each register."],
        "solution": "ORG 100h\n\nCNT0 EQU 0F10h\nCNT1 EQU 0F12h\nCTRL EQU 0F16h\n\nMOV DX, CTRL\nMOV AL, 34h     ; C0, LSB/MSB, mode 2\nOUT DX, AL\nMOV DX, CNT0\nMOV AX, 1000\nOUT DX, AL\nMOV AL, AH\nOUT DX, AL\n\nMOV DX, CTRL\nMOV AL, 76h     ; C1, LSB/MSB, mode 3\nOUT DX, AL\nMOV DX, CNT1\nMOV AX, 500\nOUT DX, AL\nMOV AL, AH\nOUT DX, AL\n\nRET\n",
        "checks": {"outs": [[_o(0xF16, 0x34, "C0 control 34h"), _o(0xF10, 0xE8, "C0 LSB E8h"), _o(0xF10, 0x03, "C0 MSB 03h")],
                            [_o(0xF16, 0x76, "C1 control 76h"), _o(0xF12, 0xF4, "C1 LSB F4h"), _o(0xF12, 0x01, "C1 MSB 01h")]]},
    },
    # ------------------------------------------------------------------ TRACK 8
    {
        "id": "t8-1", "track": 8, "title": "8259 Init: ICW1, ICW2, ICW4, OCW1",
        "concept": """The 8259 has 2 addresses: **A0 = 0** (command) and **A0 = 1** (data). Initialisation order is fixed:

1. ICW1 -> A0 = 0. `13h` = edge, single, ICW4 needed.
2. ICW2 -> A0 = 1. Base vector type (multiple of 8).
3. ICW3 -> A0 = 1, **only in cascade** (SNGL = 0).
4. ICW4 -> A0 = 1. `01h` = 8086 mode, normal EOI.
5. OCW1 (mask) -> A0 = 1. 1 = masked.""",
        "task": "8259 at 20h (A0=0) / 21h (A0=1). Single 8259, edge triggered, base type 08h, 8086 mode, normal EOI. Enable only IR0.",
        "starter": "ORG 100h\n\nPIC_CMD  EQU 20h\nPIC_DATA EQU 21h\n\n; TODO: ICW1, ICW2, ICW4, OCW1\n\nRET\n",
        "hints": ["ICW1 13h, ICW2 08h, ICW4 01h.", "Enable only IR0: OCW1 = 1111 1110b = 0FEh."],
        "solution": "ORG 100h\n\nPIC_CMD  EQU 20h\nPIC_DATA EQU 21h\n\nMOV AL, 13h     ; ICW1: edge, single, ICW4\nOUT PIC_CMD, AL\nMOV AL, 08h     ; ICW2: base type 08h\nOUT PIC_DATA, AL\nMOV AL, 01h     ; ICW4: 8086, normal EOI\nOUT PIC_DATA, AL\nMOV AL, 0FEh    ; OCW1: only IR0 enabled\nOUT PIC_DATA, AL\n\nRET\n",
        "checks": {"outs": [[_o(0x20, 0x13, "ICW1 13h to 20h"), _o(0x21, 0x08, "ICW2 08h to 21h"),
                             _o(0x21, 0x01, "ICW4 01h to 21h"), _o(0x21, 0xFE, "OCW1 0FEh to 21h")]]},
    },
    {
        "id": "t8-2", "track": 8, "title": "IVT Setup for IR2",
        "concept": """With ICW2 = 40h, IR2 produces vector type **42h**. Its IVT entry is at `42h x 4 = 108h` in segment 0000h: **IP at 0000:0108h, CS at 0000:010Ah**.

```asm
MOV AX, 0
MOV ES, AX
MOV WORD PTR ES:[0108h], OFFSET isr
MOV WORD PTR ES:[010Ah], CS
```

Install the vector **before** unmasking the IR line and executing `STI`.""",
        "task": "8259 at 20h/21h: ICW1 13h, ICW2 40h, ICW4 01h, enable only IR2. Install ISR in the IVT for IR2, then STI. The ISR sends a non-specific EOI and returns with IRET.",
        "starter": "ORG 100h\n\nPIC_CMD  EQU 20h\nPIC_DATA EQU 21h\n\n; TODO: IVT entry for type 42h\n; TODO: 8259 init\n; TODO: STI and wait\n\nisr:\n    ; TODO: EOI + IRET\n",
        "hints": ["IVT address = 42h * 4 = 108h.", "OCW1 enabling only IR2 = 0FBh.",
                  "ISR: `MOV AL, 20h` / `OUT PIC_CMD, AL` / `IRET` (save AX with PUSH/POP)."],
        "solution": "ORG 100h\n\nPIC_CMD  EQU 20h\nPIC_DATA EQU 21h\n\nCLI\nMOV AX, 0\nMOV ES, AX\nMOV WORD PTR ES:[0108h], OFFSET isr   ; IP for type 42h\nMOV WORD PTR ES:[010Ah], CS           ; CS for type 42h\n\nMOV AL, 13h     ; ICW1\nOUT PIC_CMD, AL\nMOV AL, 40h     ; ICW2: base 40h -> IR2 = 42h\nOUT PIC_DATA, AL\nMOV AL, 01h     ; ICW4\nOUT PIC_DATA, AL\nMOV AL, 0FBh    ; OCW1: enable IR2 only\nOUT PIC_DATA, AL\nSTI\nwait_here:\nJMP wait_here\n\nisr:\n    PUSH AX\n    MOV AL, 20h     ; non-specific EOI\n    OUT PIC_CMD, AL\n    POP AX\n    IRET\n",
        "checks": {"outs": [[_o(0x20, 0x13, "ICW1 13h"), _o(0x21, 0x40, "ICW2 40h"), _o(0x21, 0x01, "ICW4 01h"),
                             _o(0x21, 0xFB, "OCW1 0FBh (IR2 enabled)")]],
                   "ivt": [0x108], "sti": True, "isr_outs": [[_o(0x20, 0x20, "EOI 20h to 20h")]], "allow_loop": True},
    },
    {
        "id": "t8-3", "track": 8, "title": "Writing a Proper ISR",
        "concept": """An interrupt can arrive between **any** two instructions, so an ISR must:

1. Save every register it changes (`PUSH`),
2. Do its work,
3. Send **EOI** to the 8259 (`20h` to the A0 = 0 port) unless AEOI is on,
4. Restore registers (`POP`, reverse order),
5. Return with **`IRET`** (pops IP, CS and FLAGS), never `RET`.""",
        "task": "8259 at 20h/21h, base type 08h, only IR0 enabled. Install ISR for IR0 (IVT at 08h*4 = 20h). The ISR increments the word TICKS, sends EOI and returns. Save and restore every register you use.",
        "starter": "ORG 100h\n\nPIC_CMD  EQU 20h\nPIC_DATA EQU 21h\n\n; TODO: IVT entry, 8259 init (13h, 08h, 01h, 0FEh), STI\n\nisr:\n    ; TODO\n\nticks DW 0\n",
        "hints": ["IVT address for IR0 = 08h * 4 = 20h (IP) and 22h (CS).", "`INC ticks` inside the ISR.",
                  "End with `MOV AL, 20h` / `OUT PIC_CMD, AL` / `POP AX` / `IRET`."],
        "solution": "ORG 100h\n\nPIC_CMD  EQU 20h\nPIC_DATA EQU 21h\n\nCLI\nMOV AX, 0\nMOV ES, AX\nMOV WORD PTR ES:[0020h], OFFSET isr\nMOV WORD PTR ES:[0022h], CS\nMOV AL, 13h\nOUT PIC_CMD, AL\nMOV AL, 08h\nOUT PIC_DATA, AL\nMOV AL, 01h\nOUT PIC_DATA, AL\nMOV AL, 0FEh\nOUT PIC_DATA, AL\nSTI\nidle:\nJMP idle\n\nisr:\n    PUSH AX\n    INC ticks\n    MOV AL, 20h     ; EOI\n    OUT PIC_CMD, AL\n    POP AX\n    IRET\n\nticks DW 0\n",
        "checks": {"outs": [[_o(0x20, 0x13, "ICW1 13h"), _o(0x21, 0x08, "ICW2 08h"), _o(0x21, 0x01, "ICW4 01h"),
                             _o(0x21, 0xFE, "OCW1 0FEh")]],
                   "ivt": [0x20], "sti": True, "isr_outs": [[_o(0x20, 0x20, "EOI 20h")]], "isr_vars": {"TICKS": 1},
                   "isr_preserve": True, "allow_loop": True,
                   "require": [(r"\bIRET\b", "Return from the ISR with IRET."), (r"\bPUSH\b", "Save registers in the ISR.")]},
    },
    {
        "id": "t8-4", "track": 8, "title": "Cascaded 8259s",
        "concept": """Cascade = a slave 8259's INT pin drives one master IR input. Both get **ICW1 = 11h** (SNGL = 0) and an ICW3:

- Master ICW3: bit mask of IR lines with slaves. Slave on IR2 -> `04h`.
- Slave ICW3: its ID = master IR number -> `02h`.

A slave interrupt's ISR must send **EOI to the slave, then to the master**.""",
        "task": "Master at 20h/21h (base 08h), slave at 0A0h/0A1h (base 70h) on master IR2. 8086 mode, normal EOI. Master enables IR0 and IR2; slave enables IR0. Install SLAVE_ISR for slave IR0 (type 70h) and make it EOI both chips.",
        "starter": "ORG 100h\n\nM_CMD  EQU 20h\nM_DATA EQU 21h\nS_CMD  EQU 0A0h\nS_DATA EQU 0A1h\n\n; TODO: master ICW1-4 + OCW1, slave ICW1-4 + OCW1, IVT for type 70h, STI\n\nslave_isr:\n    ; TODO\n",
        "hints": ["Master: 11h, 08h, 04h, 01h, OCW1 0FAh.", "Slave: 11h, 70h, 02h, 01h, OCW1 0FEh.",
                  "IVT for type 70h is at 70h*4 = 1C0h.", "EOI: `OUT S_CMD, AL` then `OUT M_CMD, AL` with AL = 20h."],
        "solution": "ORG 100h\n\nM_CMD  EQU 20h\nM_DATA EQU 21h\nS_CMD  EQU 0A0h\nS_DATA EQU 0A1h\n\nCLI\n; master\nMOV AL, 11h     ; ICW1: edge, cascade, ICW4\nOUT M_CMD, AL\nMOV AL, 08h     ; ICW2\nOUT M_DATA, AL\nMOV AL, 04h     ; ICW3: slave on IR2\nOUT M_DATA, AL\nMOV AL, 01h     ; ICW4\nOUT M_DATA, AL\nMOV AL, 0FAh    ; OCW1: IR0, IR2 enabled\nOUT M_DATA, AL\n; slave\nMOV AL, 11h\nOUT S_CMD, AL\nMOV AL, 70h     ; ICW2\nOUT S_DATA, AL\nMOV AL, 02h     ; ICW3: slave ID 2\nOUT S_DATA, AL\nMOV AL, 01h\nOUT S_DATA, AL\nMOV AL, 0FEh    ; OCW1: slave IR0\nOUT S_DATA, AL\n; IVT type 70h\nMOV AX, 0\nMOV ES, AX\nMOV WORD PTR ES:[01C0h], OFFSET slave_isr\nMOV WORD PTR ES:[01C2h], CS\nSTI\nforever:\nJMP forever\n\nslave_isr:\n    PUSH AX\n    MOV AL, 20h\n    OUT S_CMD, AL   ; EOI slave first\n    OUT M_CMD, AL   ; then master\n    POP AX\n    IRET\n",
        "checks": {"outs": [[_o(0x20, 0x11, "master ICW1 11h"), _o(0x21, 0x08, "master ICW2 08h"),
                             _o(0x21, 0x04, "master ICW3 04h"), _o(0x21, 0x01, "master ICW4 01h"),
                             _o(0x21, 0xFA, "master OCW1 0FAh")],
                            [_o(0xA0, 0x11, "slave ICW1 11h"), _o(0xA1, 0x70, "slave ICW2 70h"),
                             _o(0xA1, 0x02, "slave ICW3 02h"), _o(0xA1, 0x01, "slave ICW4 01h"),
                             _o(0xA1, 0xFE, "slave OCW1 0FEh")]],
                   "ivt": [0x1C0], "sti": True,
                   "isr_outs": [[_o(0xA0, 0x20, "EOI 20h to the slave (0A0h)"), _o(0x20, 0x20, "then EOI 20h to the master (20h)")]],
                   "allow_loop": True},
    },
]

for _l in LESSONS:
    if _l["checks"].get("ivt"):
        _l["checks"].setdefault("require", []).append(
   (r"\bCS\b", "Store CS in the second word of the IVT entry (IP at n*4, CS at n*4+2)."))

LESSON_INDEX = {l["id"]: l for l in LESSONS}


def lesson_list() -> list[dict[str, Any]]:
    return [{"id": l["id"], "track": l["track"], "track_title": TRACKS[l["track"]], "title": l["title"]} for l in LESSONS]


def public_lesson(lesson_id: str, with_solution: bool = False) -> dict[str, Any]:
    l = LESSON_INDEX[lesson_id]
    keys = ["id", "track", "title", "concept", "task", "starter", "hints"] + (["solution"] if with_solution else [])
    out = {k: l[k] for k in keys}
    out["track_title"] = TRACKS[l["track"]]
    return out


def _clean(code: str) -> str:
    lines = [asm_sim.strip_comment(l) for l in code.splitlines()]
    return "\n".join(re.sub(r"\s+", " ", l).upper() for l in lines if l)


def _fmt_out(o: tuple[int, int, int]) -> str:
    return f"{o[0]:X}h<-{o[1]:02X}h"


def _match_seq(outs, seq):
    """Greedy subsequence match. Returns index in seq of the first missing item, or None."""
    i = 0
    for port, val, _w in outs:
        if i < len(seq) and port == seq[i][0] and (seq[i][1] is None or val & 0xFF == seq[i][1]):
            i += 1
    return None if i == len(seq) else i


def _seq_feedback(outs, seq, idx, where="Your program") -> str:
    port, val, note = seq[idx]
    prev = f" after {seq[idx - 1][2]}" if idx else ""
    to_port = [o for o in outs if o[0] == port]
    msg = f"Missing: {note}{prev}."
    if to_port:
        msg += f" Writes to port {port:X}h were: " + ", ".join(f"{o[1]:02X}h" for o in to_port) + "."
        if idx and seq[idx - 1][0] == port and val is not None and any(o[1] == val for o in to_port):
            msg += " Check the ORDER (LSB first, then MSB / ICWs in sequence)."
    else:
        msg += f" {where} never wrote to port {port:X}h."
    return msg


def check_code(lesson_id: str, code: str) -> dict[str, Any]:
    return check_program(code, LESSON_INDEX[lesson_id]["checks"])


def check_program(code: str, chk: dict[str, Any]) -> dict[str, Any]:
    items: list[dict[str, Any]] = []

    def add(ok: bool, msg: str):
        items.append({"ok": bool(ok), "message": msg})

    clean = _clean(code)
    if not clean.strip():
        return {"passed": False, "items": [{"ok": False, "message": "The editor is empty."}], "run": None}
    for pat, msg in chk.get("require", []):
        add(re.search(pat, clean) is not None, msg)
    for pat, msg in chk.get("forbid", []):
        if re.search(pat, clean):
            add(False, msg)

    res = asm_sim.run(code, inputs={k: v for k, v in chk.get("inputs", {}).items()})
    run_info = {"halted": res.halted, "error": res.error, "error_line": res.error_line,
                "regs": {k: f"{v:04X}h" for k, v in res.regs.items()},
                "flags": res.flags, "outs": [_fmt_out(o) for o in res.outs], "console": res.console, "steps": res.steps}
    if res.error:
        add(False, f"Line {res.error_line}: {res.error}" if res.error_line else res.error)
        return {"passed": False, "items": items, "run": run_info}
    if res.halted.startswith("step limit") and not chk.get("allow_loop"):
        add(False, "The program never finished (endless loop?). Check your loop counter and jumps.")
    if "halted" in chk:
        add(res.halted == chk["halted"], f"Program should end with {chk['halted']} (it ended with: {res.halted}).")

    for reg, want in chk.get("regs", {}).items():
        got = res.reg(reg)
        w = 2 if reg in ("AL", "AH", "BL", "BH", "CL", "CH", "DL", "DH") else 4
        add(got == want, f"{reg} = {want:0{w}X}h" + ("" if got == want else f" (yours: {got:0{w}X}h)"))
    for flag, want in chk.get("flags", {}).items():
        got = res.flags.get(flag)
        add(got == want, f"{flag} = {want}" + ("" if got == want else f" (yours: {got})"))
    for var, want in chk.get("vars", {}).items():
        got = res.var(var)
        if got is None:
            add(False, f"Variable {var} is missing - keep the data definitions from the starter.")
        else:
            add(got == want, f"{var} = {want:X}h" + ("" if got == want else f" (yours: {got:X}h)"))
    for var, want in chk.get("bytes", {}).items():
        info = res.vars.get(var)
        if not info:
            add(False, f"Variable {var} is missing.")
            continue
        got = [res.byte(info[0] + i) for i in range(len(want))]
        text = "".join(chr(c) if 32 <= c < 127 else "." for c in want)
        add(got == want, f"{var} holds '{text}'" + ("" if got == want else
                                                     " (yours: " + " ".join(f"{c:02X}h" for c in got) + ")"))
    if "console" in chk:
        add(res.console == chk["console"], f"Console prints '{chk['console']}'" +
            ("" if res.console == chk["console"] else f" (yours: '{res.console}')"))
    for seq in chk.get("outs", []):
        idx = _match_seq(res.outs, seq)
        if idx is None:
            add(True, "OUT sequence: " + ", ".join(s[2] for s in seq))
        else:
            add(False, _seq_feedback(res.outs, seq, idx))
    for port, count in chk.get("port_writes", {}).items():
        n = sum(1 for o in res.outs if o[0] == port)
        add(n == count, f"Exactly {count} write(s) to port {port:X}h" + ("" if n == count else f" (yours: {n})"))
    for port in chk.get("ins", []):
        add(port in res.ins, f"Read port {port:X}h with IN")
    if chk.get("sti"):
        add(res.sti, "Enable interrupts with STI after initialising")
    if chk.get("balanced"):
        pushes = len(re.findall(r"\bPUSH\b", clean))
        pops = len(re.findall(r"\bPOP\b", clean))
        add(pushes == pops and res.regs["SP"] == 0xFFFE,
            "PUSH and POP are balanced" + ("" if pushes == pops else f" ({pushes} PUSH vs {pops} POP)"))

    isr_label = None
    label_by_addr = {v: k for k, v in res.labels.items()}
    for addr in chk.get("ivt", []):
        ip = res.word(addr)
        isr_label = label_by_addr.get(ip)
        add(isr_label is not None,
            f"IVT entry at 0000:{addr:04X}h holds the ISR offset" +
            ("" if isr_label else f" (found {ip:04X}h - store OFFSET of your ISR label at {addr:04X}h, CS at {addr + 2:04X}h)"))
    if chk.get("isr_outs") or chk.get("isr_vars"):
        if isr_label is None:
            add(False, "Could not run the ISR because the IVT entry is not set.")
        else:
            isr = asm_sim.run(code, entry=isr_label)
            if isr.error:
                add(False, f"ISR ({isr_label.lower()}), line {isr.error_line}: {isr.error}")
            else:
                add(isr.halted == "IRET", f"ISR returns with IRET (it ended with: {isr.halted})")
                for seq in chk.get("isr_outs", []):
                    idx = _match_seq(isr.outs, seq)
                    add(idx is None, "ISR: " + ", ".join(s[2] for s in seq) if idx is None
                        else "ISR: " + _seq_feedback(isr.outs, seq, idx, "Your ISR"))
                for var, want in chk.get("isr_vars", {}).items():
                    got = isr.var(var)
                    add(got == want, f"After one interrupt {var} = {want}" + ("" if got == want else f" (yours: {got})"))
                if chk.get("isr_preserve"):
                    changed = [r for r in ("AX", "BX", "CX", "DX", "SI", "DI", "BP")
                               if isr.regs[r] != 0]
                    add(not changed, "ISR preserves registers" +
                        ("" if not changed else f" ({', '.join(changed)} changed - PUSH/POP them)"))

    passed = all(i["ok"] for i in items) and bool(items)
    return {"passed": passed, "items": items, "run": run_info}


def export_lesson(lesson_id: str, code: str, export_dir: Path) -> Path:
    if lesson_id not in LESSON_INDEX:
        raise KeyError(lesson_id)
    export_dir.mkdir(parents=True, exist_ok=True)
    path = export_dir / f"{lesson_id}.asm"
    header = f"; {lesson_id}: {LESSON_INDEX[lesson_id]['title']}\n; exported from 8086 Microprocessor & Interfacing Lab\n\n"
    body = code if code.startswith(f"; {lesson_id}:") else header + code
    path.write_text(body.replace("\r\n", "\n"), encoding="utf-8")
    return path
