"""8 integrated exam-style interfacing challenges.

Each challenge has three stages graded together:
  1. Address decoding  - hex address of every register of every chip
  2. Control words     - every command byte / count / IVT address the design needs
  3. Assembly          - init (and ISR) code, checked on the 8086 interpreter
Stage-3 port addresses are derived from the stage-1 decoder, so the three stages
can never disagree.
"""
from __future__ import annotations

from typing import Any

from . import address_decoder as ad
from .asm_curriculum import check_program
from .control_words import bit_diff, explain, parse_hex


def _p(problem, dev: int, reg: int) -> int:
    return problem["devices"][dev]["registers"][reg]["address"]


def _o(port: int, value: int | None, note: str):
    return (port, value, note)


def _cw(key, label, answer, kind=None, why=""):
    return {"key": key, "label": label, "answer": answer, "kind": kind, "why": why}


def _equ(problem) -> str:
    lines = []
    for d in problem["devices"]:
        names = {"8255": ["PA", "PB", "PC", "CTRL"], "8253": ["CNT0", "CNT1", "CNT2", "CTRL"],
                 "8259": ["CMD", "DATA"]}[d["chip"]]
        for r, n in zip(d["registers"], names):
            lines.append(f"{d['label']}_{n:<5} EQU 0{r['address']:04X}h   ; {d['title']} {r['name']}")
    return "\n".join(lines)


def _build() -> list[dict[str, Any]]:
    out = []

    # ------------------------------------------------------------------ B1
    spec = {"bus": "even", "method": "138", "cba": [5, 4, 3], "fixed": {"A7": 1, "A6": 0},
            "devices": [{"chip": "8255", "y": 2, "label": "PPI"}], "difficulty": "exam"}
    pr = ad.build_problem(spec)
    pa, ctrl = _p(pr, 0, 0), _p(pr, 0, 3)
    out.append({
        "id": "b1", "title": "LED Chaser on the Even Bank",
        "scenario": "An 8255 sits on the 8086 even bank (D7-D0), selected by Y2# of a 74LS138. Eight LEDs hang on Port A. "
                    "Configure all ports as mode 0 outputs and start a one-LED chaser: write 01h to Port A, then keep "
                    "rotating the pattern left and writing it again.",
        "problem": pr,
        "words": [_cw("ppi_cw", "8255 mode-set word", 0x80, "8255_mode", "All ports output, mode 0 -> 1000 0000b.")],
        "code": {
            "task": "Initialise the 8255, write 01h to Port A, then loop: rotate left, write to Port A.",
            "checks": {"outs": [[_o(ctrl, 0x80, f"80h to the 8255 control register ({ctrl:X}h)"),
                                 _o(pa, 0x01, f"01h to Port A ({pa:X}h)"), _o(pa, 0x02, "02h to Port A (rotated)")]],
                       "require": [(r"\b(ROL|SHL|RCL)\b", "Move the lit LED with ROL.")], "allow_loop": True},
            "solution": f"ORG 100h\n\nMOV AL, 80h\nOUT {ctrl:02X}h, AL      ; all outputs\nMOV AL, 01h\nchase:\nOUT {pa:02X}h, AL      ; Port A\nROL AL, 1\nJMP chase\n",
        },
    })

    # ------------------------------------------------------------------ B2
    spec = {"bus": "8bit", "method": "gates", "gate_style": "NAND",
            "fixed": {"A7": 1, "A6": 1, "A5": 1, "A4": 1, "A3": 0, "A2": 0},
            "devices": [{"chip": "8253", "label": "PIT"}], "difficulty": "beginner"}
    pr = ad.build_problem(spec)
    c2, ctrl = _p(pr, 0, 2), _p(pr, 0, 3)
    out.append({
        "id": "b2", "title": "1 kHz Tone Generator",
        "scenario": "An 8253 is decoded by a NAND gate on an 8-bit bus. CLK2 = 2 MHz and OUT2 drives a speaker. Produce a "
                    "1 kHz square wave on OUT2 using a 16-bit binary count.",
        "problem": pr,
        "words": [_cw("pit_cw", "8253 control word (Counter 2)", 0xB6, "8253_cw", "C2, LSB/MSB, mode 3, binary = 1011 0110b."),
                  _cw("lsb", "Count LSB", 0xD0, None, "N = 2 MHz / 1 kHz = 2000 = 07D0h -> LSB D0h."),
                  _cw("msb", "Count MSB", 0x07, None, "MSB of 07D0h.")],
        "code": {
            "task": "Program Counter 2 for the 1 kHz tone (control word, then LSB, then MSB).",
            "checks": {"outs": [[_o(ctrl, 0xB6, f"0B6h to the control register ({ctrl:X}h)"),
                                 _o(c2, 0xD0, f"LSB D0h to Counter 2 ({c2:X}h)"), _o(c2, 0x07, "MSB 07h to Counter 2")]]},
            "solution": f"ORG 100h\n\nMOV AL, 0B6h\nOUT 0{ctrl:02X}h, AL\nMOV AX, 2000\nOUT 0{c2:02X}h, AL     ; LSB\nMOV AL, AH\nOUT 0{c2:02X}h, AL     ; MSB\nRET\n",
        },
    })

    # ------------------------------------------------------------------ B3
    spec = {"bus": "even", "method": "138", "cba": [4, 3, 2], "fixed": {"A7": 1, "A6": 0, "A5": 0},
            "devices": [{"chip": "8259", "y": 6, "label": "PIC"}], "difficulty": "exam"}
    pr = ad.build_problem(spec)
    cmd, data = _p(pr, 0, 0), _p(pr, 0, 1)
    out.append({
        "id": "b3", "title": "Single 8259 with IVT Setup",
        "scenario": "A single 8259 on the even bank (Y6# of a 74LS138) receives a push-button on IR5 (edge triggered). "
                    "Vector base type is 80h, 8086 mode, normal EOI. Only IR5 may be enabled. Install BUTTON_ISR "
                    "in the IVT; the ISR sends a non-specific EOI.",
        "problem": pr,
        "words": [_cw("icw1", "ICW1", 0x13, "8259_icw1", "Edge, single, ICW4 needed."),
                  _cw("icw2", "ICW2", 0x80, "8259_icw2", "Base type 80h."),
                  _cw("icw4", "ICW4", 0x01, "8259_icw4", "8086 mode, normal EOI."),
                  _cw("ocw1", "OCW1 (IMR)", 0xDF, "8259_ocw1", "Only IR5 enabled = 1101 1111b."),
                  _cw("ivt", "IVT byte address for IR5", 0x214, None, "(80h + 5) x 4 = 85h x 4 = 214h.")],
        "code": {
            "task": "Install the vector, initialise the 8259, STI. Write BUTTON_ISR with EOI and IRET.",
            "checks": {"outs": [[_o(cmd, 0x13, f"ICW1 13h to {cmd:X}h"), _o(data, 0x80, f"ICW2 80h to {data:X}h"),
                                 _o(data, 0x01, "ICW4 01h"), _o(data, 0xDF, "OCW1 0DFh")]],
                       "ivt": [0x214], "sti": True, "isr_outs": [[_o(cmd, 0x20, f"EOI 20h to {cmd:X}h")]],
                       "require": [(r"\bIRET\b", "End the ISR with IRET."), (r"\bCS\b", "Store CS in the IVT entry.")],
                       "allow_loop": True},
            "solution": f"ORG 100h\n\nCLI\nMOV AX, 0\nMOV ES, AX\nMOV WORD PTR ES:[0214h], OFFSET button_isr\nMOV WORD PTR ES:[0216h], CS\nMOV AL, 13h\nOUT {cmd:02X}h, AL\nMOV AL, 80h\nOUT {data:02X}h, AL\nMOV AL, 01h\nOUT {data:02X}h, AL\nMOV AL, 0DFh\nOUT {data:02X}h, AL\nSTI\nmain:\nJMP main\n\nbutton_isr:\n    PUSH AX\n    MOV AL, 20h\n    OUT {cmd:02X}h, AL\n    POP AX\n    IRET\n",
        },
    })

    # ------------------------------------------------------------------ B4
    spec = {"bus": "even", "method": "138", "cba": [5, 4, 3], "fixed": {"A7": 1, "A6": 0},
            "devices": [{"chip": "8255", "y": 0, "label": "PPI"}, {"chip": "8253", "y": 1, "label": "PIT"},
                        {"chip": "8259", "y": 2, "label": "PIC"}], "difficulty": "exam"}
    pr = ad.build_problem(spec)
    pa, pctrl = _p(pr, 0, 0), _p(pr, 0, 3)
    c0, tctrl = _p(pr, 1, 0), _p(pr, 1, 3)
    cmd, data = _p(pr, 2, 0), _p(pr, 2, 1)
    out.append({
        "id": "b4", "title": "Timer Interrupt Toggles LEDs (8253 -> 8259 IR2 -> 8255)",
        "scenario": "Three chips share one 74LS138 on the even bank. CLK0 of the 8253 is 1 MHz and OUT0 drives IR2 of the "
                    "8259. Generate 100 interrupts per second (mode 2). The 8259 uses base type 20h, edge triggered, "
                    "single, 8086 mode; only IR2 enabled. On every interrupt the ISR toggles all eight Port A LEDs "
                    "(keep the pattern in the byte LEDS) and sends EOI.",
        "problem": pr,
        "words": [_cw("ppi_cw", "8255 mode-set word", 0x80, "8255_mode", "All outputs, mode 0."),
                  _cw("pit_cw", "8253 control word (Counter 0)", 0x34, "8253_cw", "C0, LSB/MSB, mode 2, binary."),
                  _cw("lsb", "Count LSB", 0x10, None, "N = 1 MHz / 100 Hz = 10000 = 2710h -> LSB 10h."),
                  _cw("msb", "Count MSB", 0x27, None, "MSB 27h."),
                  _cw("icw1", "ICW1", 0x13, "8259_icw1", "Edge, single, ICW4."),
                  _cw("icw2", "ICW2", 0x20, "8259_icw2", "Base 20h."),
                  _cw("icw4", "ICW4", 0x01, "8259_icw4", "8086 mode."),
                  _cw("ocw1", "OCW1 (IMR)", 0xFB, "8259_ocw1", "Only IR2 enabled."),
                  _cw("ivt", "IVT byte address for IR2", 0x88, None, "(20h + 2) x 4 = 88h.")],
        "code": {
            "task": "Initialise all three chips, install TIMER_ISR at the IR2 vector, STI. The ISR: XOR LEDS with 0FFh, "
                    "write it to Port A, send EOI, IRET.",
            "starter_extra": "leds DB 00h\n",
            "checks": {"outs": [[_o(pctrl, 0x80, "8255 control 80h")],
                                [_o(tctrl, 0x34, "8253 control 34h"), _o(c0, 0x10, "Counter 0 LSB 10h"),
                                 _o(c0, 0x27, "Counter 0 MSB 27h")],
                                [_o(cmd, 0x13, "ICW1 13h"), _o(data, 0x20, "ICW2 20h"), _o(data, 0x01, "ICW4 01h"),
                                 _o(data, 0xFB, "OCW1 0FBh")]],
                       "ivt": [0x88], "sti": True,
                       "isr_outs": [[_o(pa, 0xFF, f"toggled LEDS (0FFh) to Port A ({pa:X}h)"),
                                     _o(cmd, 0x20, f"EOI 20h to {cmd:X}h")]],
                       "require": [(r"\bIRET\b", "End the ISR with IRET."), (r"\bCS\b", "Store CS in the IVT entry.")],
                       "allow_loop": True},
            "solution": f"ORG 100h\n\nCLI\nMOV AL, 80h\nOUT {pctrl:02X}h, AL      ; 8255: all outputs\nMOV AL, 34h\nOUT {tctrl:02X}h, AL      ; 8253: C0 mode 2\nMOV AX, 10000\nOUT {c0:02X}h, AL\nMOV AL, AH\nOUT {c0:02X}h, AL\nMOV AX, 0\nMOV ES, AX\nMOV WORD PTR ES:[0088h], OFFSET timer_isr\nMOV WORD PTR ES:[008Ah], CS\nMOV AL, 13h\nOUT {cmd:02X}h, AL\nMOV AL, 20h\nOUT {data:02X}h, AL\nMOV AL, 01h\nOUT {data:02X}h, AL\nMOV AL, 0FBh\nOUT {data:02X}h, AL\nSTI\nidle:\nJMP idle\n\ntimer_isr:\n    PUSH AX\n    XOR leds, 0FFh\n    MOV AL, leds\n    OUT {pa:02X}h, AL\n    MOV AL, 20h\n    OUT {cmd:02X}h, AL\n    POP AX\n    IRET\n\nleds DB 00h\n",
        },
    })

    # ------------------------------------------------------------------ B5
    spec = {"bus": "8bit", "method": "138", "cba": [4, 3, 2], "fixed": {"A7": 1, "A6": 1, "A5": 0},
            "devices": [{"chip": "8255", "y": 4, "label": "PPI"}], "difficulty": "intermediate"}
    pr = ad.build_problem(spec)
    pa, pc, ctrl = _p(pr, 0, 0), _p(pr, 0, 2), _p(pr, 0, 3)
    out.append({
        "id": "b5", "title": "Keypad Scan + 7-Segment Display",
        "scenario": "An 8255 (Y4# of a 74LS138, 8-bit bus) drives a common-cathode 7-segment display on Port A "
                    "(bit0 = a ... bit6 = g). A 4x4 keypad uses PC3-PC0 as column outputs (active low) and PC7-PC4 as "
                    "row inputs. Port B is unused (output). All mode 0. Show the digit 5, drive column 0 low, and "
                    "read the rows.",
        "problem": pr,
        "words": [_cw("ppi_cw", "8255 mode-set word", 0x88, "8255_mode", "A out, PC upper IN, B out, PC lower out = 1000 1000b."),
                  _cw("seg5", "7-segment code for '5'", 0x6D, None, "Segments a, c, d, f, g -> gfedcba = 1101101b = 6Dh."),
                  _cw("col0", "Port C value: column 0 low", 0x0E, None, "PC3-PC0 = 1110b (only PC0 low).")],
        "code": {
            "task": "Initialise the 8255, write 6Dh to Port A, write 0Eh to Port C, then read Port C (rows) with IN.",
            "checks": {"outs": [[_o(ctrl, 0x88, f"88h to control ({ctrl:X}h)"), _o(pa, 0x6D, f"6Dh to Port A ({pa:X}h)"),
                                 _o(pc, 0x0E, f"0Eh to Port C ({pc:X}h)")]], "ins": [pc]},
            "solution": f"ORG 100h\n\nMOV AL, 88h\nOUT 0{ctrl:02X}h, AL\nMOV AL, 6Dh     ; '5'\nOUT 0{pa:02X}h, AL\nMOV AL, 0Eh     ; column 0 low\nOUT 0{pc:02X}h, AL\nIN  AL, 0{pc:02X}h  ; rows on PC7-PC4\nRET\n",
        },
    })

    # ------------------------------------------------------------------ B6
    spec = {"bus": "odd", "method": "138", "cba": [4, 3, 2], "fixed": {"A15": 1, "A14": 0, "A13": 0},
            "devices": [{"chip": "8259", "y": 0, "label": "MPIC"}, {"chip": "8259", "y": 1, "label": "SPIC"}],
            "difficulty": "exam"}
    pr = ad.build_problem(spec)
    mc, md = _p(pr, 0, 0), _p(pr, 0, 1)
    sc, sd = _p(pr, 1, 0), _p(pr, 1, 1)
    out.append({
        "id": "b6", "title": "Cascaded 8259s on the Odd Bank",
        "scenario": "Two 8259s sit on the odd bank (D15-D8), master on Y0#, slave on Y1#, partially decoded. The slave's "
                    "INT drives master IR3. Master base type 40h, slave base type 48h, edge triggered, 8086 mode, "
                    "normal EOI. Master enables only IR3; slave enables only IR0.",
        "problem": pr,
        "words": [_cw("m_icw1", "Master ICW1", 0x11, "8259_icw1", "Edge, cascade, ICW4."),
                  _cw("m_icw2", "Master ICW2", 0x40, "8259_icw2", "Base 40h."),
                  _cw("m_icw3", "Master ICW3", 0x08, "8259_icw3m", "Slave on IR3 -> bit 3 = 0000 1000b."),
                  _cw("m_icw4", "Master ICW4", 0x01, "8259_icw4", "8086 mode."),
                  _cw("m_ocw1", "Master OCW1", 0xF7, "8259_ocw1", "Only IR3 enabled = 1111 0111b."),
                  _cw("s_icw1", "Slave ICW1", 0x11, "8259_icw1", "Edge, cascade, ICW4."),
                  _cw("s_icw2", "Slave ICW2", 0x48, "8259_icw2", "Base 48h."),
                  _cw("s_icw3", "Slave ICW3", 0x03, "8259_icw3s", "Slave ID = master IR3."),
                  _cw("s_icw4", "Slave ICW4", 0x01, "8259_icw4", "8086 mode."),
                  _cw("s_ocw1", "Slave OCW1", 0xFE, "8259_ocw1", "Only IR0 enabled.")],
        "code": {
            "task": "Initialise master then slave. The ports are above 0FFh, so every OUT must go through DX.",
            "checks": {"outs": [[_o(mc, 0x11, "master ICW1 11h"), _o(md, 0x40, "master ICW2 40h"),
                                 _o(md, 0x08, "master ICW3 08h"), _o(md, 0x01, "master ICW4 01h"),
                                 _o(md, 0xF7, "master OCW1 0F7h")],
                                [_o(sc, 0x11, "slave ICW1 11h"), _o(sd, 0x48, "slave ICW2 48h"),
                                 _o(sd, 0x03, "slave ICW3 03h"), _o(sd, 0x01, "slave ICW4 01h"),
                                 _o(sd, 0xFE, "slave OCW1 0FEh")]],
                       "require": [(r"\bOUT\s+DX\b", "Ports above 0FFh need `OUT DX, AL`.")]},
            "solution": "ORG 100h\n\n" + "".join(
                f"MOV DX, 0{port:04X}h\nMOV AL, 0{val:02X}h\nOUT DX, AL\n" for port, val in
                [(mc, 0x11), (md, 0x40), (md, 0x08), (md, 0x01), (md, 0xF7),
                 (sc, 0x11), (sd, 0x48), (sd, 0x03), (sd, 0x01), (sd, 0xFE)]) + "RET\n",
        },
    })

    # ------------------------------------------------------------------ B7
    spec = {"bus": "8bit", "method": "138", "cba": [4, 3, 2], "fixed": {"A7": 0, "A6": 1, "A5": 0},
            "devices": [{"chip": "8255", "y": 0, "label": "PPI"}, {"chip": "8253", "y": 1, "label": "PIT"}],
            "difficulty": "intermediate"}
    pr = ad.build_problem(spec)
    pctrl = _p(pr, 0, 3)
    c1, tctrl = _p(pr, 1, 1), _p(pr, 1, 3)
    out.append({
        "id": "b7", "title": "Stepper Pulse with BSR + 8253 Delay",
        "scenario": "An 8255 (Y0#) and an 8253 (Y1#) share a 74LS138 on an 8-bit bus. PC7 is the STEP line of a stepper "
                    "driver. Counter 1 (CLK1 = 1 MHz) gives a 10 ms delay in mode 0. Program the 8255 for all outputs, "
                    "load Counter 1, and pulse PC7 using BSR words (set, then reset).",
        "problem": pr,
        "words": [_cw("ppi_cw", "8255 mode-set word", 0x80, "8255_mode", "All outputs."),
                  _cw("bsr_set", "BSR: set PC7", 0x0F, "8255_bsr", "0 000 111 1."),
                  _cw("bsr_reset", "BSR: reset PC7", 0x0E, "8255_bsr", "0 000 111 0."),
                  _cw("pit_cw", "8253 control word (Counter 1)", 0x70, "8253_cw", "C1, LSB/MSB, mode 0, binary = 0111 0000b."),
                  _cw("lsb", "Count LSB", 0x10, None, "N = 10 ms x 1 MHz = 10000 = 2710h -> 10h."),
                  _cw("msb", "Count MSB", 0x27, None, "27h.")],
        "code": {
            "task": "Initialise the 8255, set PC7 (BSR), load Counter 1 for 10 ms, reset PC7 (BSR).",
            "checks": {"outs": [[_o(pctrl, 0x80, "8255 control 80h"), _o(pctrl, 0x0F, "BSR 0Fh (PC7 set)"),
                                 _o(pctrl, 0x0E, "BSR 0Eh (PC7 reset)")],
                                [_o(tctrl, 0x70, "8253 control 70h"), _o(c1, 0x10, "Counter 1 LSB 10h"),
                                 _o(c1, 0x27, "Counter 1 MSB 27h")]]},
            "solution": f"ORG 100h\n\nMOV AL, 80h\nOUT {pctrl:02X}h, AL\nMOV AL, 0Fh     ; PC7 = 1\nOUT {pctrl:02X}h, AL\nMOV AL, 70h     ; C1 mode 0\nOUT {tctrl:02X}h, AL\nMOV AX, 10000\nOUT {c1:02X}h, AL\nMOV AL, AH\nOUT {c1:02X}h, AL\nMOV AL, 0Eh     ; PC7 = 0\nOUT {pctrl:02X}h, AL\nRET\n",
        },
    })

    # ------------------------------------------------------------------ B8
    spec = {"bus": "even", "method": "138", "cba": [5, 4, 3], "fixed": {"A15": 1, "A14": 1, "A13": 0, "A12": 0},
            "devices": [{"chip": "8253", "y": 3, "label": "PIT", "bus": "even"},
                        {"chip": "8255", "y": 3, "label": "PPI", "bus": "odd"}], "difficulty": "exam"}
    pr = ad.build_problem(spec)
    c2, tctrl = _p(pr, 0, 2), _p(pr, 0, 3)
    pa, pctrl = _p(pr, 1, 0), _p(pr, 1, 3)
    out.append({
        "id": "b8", "title": "Traffic Light on a 16-bit Even/Odd Pair",
        "scenario": "One 74LS138 output (Y3#) selects a chip PAIR: the 8253 on the even bank and the 8255 on the odd bank. "
                    "A11-A6 are not decoded. Port A drives the lights: bit0 NS-red, bit1 NS-yellow, bit2 NS-green, "
                    "bit3 EW-red, bit4 EW-yellow, bit5 EW-green. CLK2 = 1 kHz; Counter 2 must give a 1 Hz square wave.",
        "problem": pr,
        "words": [_cw("ppi_cw", "8255 mode-set word", 0x80, "8255_mode", "All outputs."),
                  _cw("light", "First light pattern: NS green + EW red", 0x0C, None, "bit2 + bit3 = 0000 1100b."),
                  _cw("pit_cw", "8253 control word (Counter 2)", 0xB6, "8253_cw", "C2, LSB/MSB, mode 3, binary."),
                  _cw("lsb", "Count LSB", 0xE8, None, "N = 1000 Hz / 1 Hz = 1000 = 03E8h -> E8h."),
                  _cw("msb", "Count MSB", 0x03, None, "03h.")],
        "code": {
            "task": "Initialise both chips (all ports via DX) and show the first light pattern.",
            "checks": {"outs": [[_o(pctrl, 0x80, f"8255 control 80h ({pctrl:X}h)"), _o(pa, 0x0C, f"0Ch to Port A ({pa:X}h)")],
                                [_o(tctrl, 0xB6, f"8253 control 0B6h ({tctrl:X}h)"), _o(c2, 0xE8, "Counter 2 LSB E8h"),
                                 _o(c2, 0x03, "Counter 2 MSB 03h")]],
                       "require": [(r"\bOUT\s+DX\b", "Ports above 0FFh need `OUT DX, AL`.")]},
            "solution": f"ORG 100h\n\nMOV DX, 0{pctrl:04X}h\nMOV AL, 80h\nOUT DX, AL\nMOV DX, 0{pa:04X}h\nMOV AL, 0Ch     ; NS green, EW red\nOUT DX, AL\nMOV DX, 0{tctrl:04X}h\nMOV AL, 0B6h\nOUT DX, AL\nMOV DX, 0{c2:04X}h\nMOV AX, 1000\nOUT DX, AL\nMOV AL, AH\nOUT DX, AL\nRET\n",
        },
    })

    for ch in out:
        ch["code"]["equ"] = _equ(ch["problem"])
        ch["code"]["starter"] = ("ORG 100h\n\n" + ch["code"]["equ"] + "\n\n; TODO: your code here\n\nRET\n\n" +
                                 ch["code"].get("starter_extra", ""))
    return out


CHALLENGES = _build()
CHALLENGE_INDEX = {c["id"]: c for c in CHALLENGES}


def challenge_list() -> list[dict[str, Any]]:
    return [{"id": c["id"], "title": c["title"], "chips": sorted({d["chip"] for d in c["problem"]["devices"]})}
            for c in CHALLENGES]


def public_challenge(cid: str) -> dict[str, Any]:
    c = CHALLENGE_INDEX[cid]
    pr = c["problem"]
    devices = [{"index": d["index"], "chip": d["chip"], "title": d["title"], "label": d["label"],
                "bus_label": d["bus_label"],
                "registers": [{"id": r["id"], "name": r["name"]} for r in d["registers"]]} for d in pr["devices"]]
    return {"id": c["id"], "title": c["title"], "scenario": c["scenario"], "schematic": pr["schematic"],
            "devices": devices,
            "words": [{"key": w["key"], "label": w["label"], "kind": w["kind"]} for w in c["words"]],
            "task": c["code"]["task"], "starter": c["code"]["starter"]}


def grade_stage(cid: str, stage: int, answers: dict[str, Any]) -> dict[str, Any]:
    c = CHALLENGE_INDEX[cid]
    pr = c["problem"]
    if stage == 1:
        g = ad.grade(pr, addresses={k: str(v) for k, v in (answers or {}).items()})
        wrong = g["addresses"]["wrong"]
        return {"stage": 1, "correct": g["correct"], "wrong": wrong,
                "solution": {r["id"]: r["hex"] for d in pr["devices"] for r in d["registers"]},
                "steps": [s for d in pr["devices"] for s in [f"--- {d['label']} ({d['title']}) ---"] + d["steps"]]
                if not g["correct"] else []}
    if stage == 2:
        wrong = []
        for w in c["words"]:
            raw = (answers or {}).get(w["key"], "")
            try:
                given = parse_hex(raw)
            except (TypeError, ValueError):
                given = None
            if given != w["answer"]:
                item = {"key": w["key"], "label": w["label"], "given": raw or "(blank)",
                        "expected": f"{w['answer']:02X}h", "why": w["why"]}
                if w["kind"] and given is not None and 0 <= given <= 0xFF:
                    item["diff"] = bit_diff(w["kind"], w["answer"], given)
                wrong.append(item)
        return {"stage": 2, "correct": not wrong, "wrong": wrong,
                "solution": {w["key"]: f"{w['answer']:02X}h" for w in c["words"]},
                "explain": {w["key"]: explain(w["kind"], w["answer"]) for w in c["words"] if w["kind"]}}
    if stage == 3:
        res = check_program(str((answers or {}).get("code", "")), c["code"]["checks"])
        res["stage"] = 3
        res["correct"] = res["passed"]
        return res
    raise ValueError("stage must be 1, 2 or 3")


def solution(cid: str) -> dict[str, Any]:
    c = CHALLENGE_INDEX[cid]
    return {"addresses": {r["id"]: r["hex"] for d in c["problem"]["devices"] for r in d["registers"]},
            "words": {w["key"]: f"{w['answer']:02X}h" if w["answer"] <= 0xFF else f"{w['answer']:04X}h"
                      for w in c["words"]},
            "code": c["code"]["solution"]}
