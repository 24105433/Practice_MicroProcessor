---
name: x86-interfacing-spec
description: Authoritative Intel datasheet bitfields for the 8255A PPI, 8253 PIT, 8259A PIC and 8086 I/O address decoding (8-bit bus, even bank, odd bank, 74LS138). Load before writing or changing any control-word encoder/decoder, address decoder, curriculum checker, test, or UI text in this project.
---

# 8086 Interfacing Specification

This skill is the single source of truth for every hardware fact in the
8086 Microprocessor & Interfacing Lab. Python engine code (`app/engine/`),
tests (`tests/`) and UI explanations must agree with these files bit for bit.

## Reference files

| Chip / topic | File |
|---|---|
| 8255A Programmable Peripheral Interface | `references/8255-ppi.md` |
| 8253 Programmable Interval Timer | `references/8253-pit.md` |
| 8259A Programmable Interrupt Controller | `references/8259-pic.md` |
| 8086 I/O address decoding & chip select | `references/8086-address-decoding.md` |

## Rules

1. Never invent a bitfield. If a value is not in a reference file, check the
   Intel datasheet and add it to the reference first.
2. Bit order is always written MSB first: `D7 D6 D5 D4 D3 D2 D1 D0`.
3. Hex values are written with an `h` suffix in explanations (`9Bh`) and with
   a leading `0` in assembly when they start with a letter (`0B6h`).
4. The canonical textbook values below are locked by `tests/` and must never
   regress:
   - 8255: `80h` (all ports out, mode 0), `9Bh` (all ports in, mode 0),
     BSR `09h` (set PC4), BSR `08h` (reset PC4).
   - 8253: `34h` (C0, LSB→MSB, mode 2, binary), `36h` (C0 mode 3),
     `B6h` (C2, LSB→MSB, mode 3, binary).
   - 8259: ICW1 `13h` (edge, single, ICW4), ICW1 `11h` (edge, cascade, ICW4),
     ICW4 `01h` (8086, normal EOI), OCW2 `20h` (non-specific EOI),
     IVT address of IRn = `(base + n) * 4`.
   - Decoding: 8-bit bus steps +1, 8086 even/odd banks step +2.
