---
name: x86-hardware-spec
description: Authoritative Intel 8086 interfacing hardware specifications for the 8255A PPI, 8253 PIT, 8259A PIC, and 8086 I/O address decoding (8-bit, 16-bit Even/Odd banks, 74LS138, and logic gates). Read the relevant reference file before editing any bitfield, decoder math, or peripheral model.
---

# x86 Hardware & Peripheral Interfacing Specifications

This skill provides exact Intel datasheet bitfield definitions, port mappings, timing equations, and 8086 I/O bus decoding rules used across the **8086 Live Hardware & Interfacing Studio**.

## Reference Index

Consult the corresponding reference document before modifying any hardware simulation, lab grading logic, or educational content:

- **8255A Programmable Peripheral Interface (PPI)**: [references/8255-ppi.md](references/8255-ppi.md)
  - Port selection (`A1, A0`), Mode Set control word (`D7=1`), and Port C Bit Set/Reset (`D7=0`).
- **8253 Programmable Interval Timer (PIT)**: [references/8253-pit.md](references/8253-pit.md)
  - Counter selection (`A1, A0`), Control Word (`SC`, `RL`, `M`, `BCD`), Modes 0–5 waveform behavior, and count formulas (`N = f_in / f_out = delay * f_in`).
- **8259A Programmable Interrupt Controller (PIC)**: [references/8259-pic.md](references/8259-pic.md)
  - Two-port (`A0`) addressing, ICW1–ICW4 initialization sequence, OCW1–OCW3 runtime commands, IVT vector calculation, and IRR/ISR/IMR state transitions.
- **8086 I/O Address Decoding**: [references/8086-address-decoding.md](references/8086-address-decoding.md)
  - Mode A (8-bit contiguous `+1`), Mode B (16-bit Even Bank `+2` even, `D0-D7`), Mode C (16-bit Odd Bank `+2` odd, `D8-D15`), 74LS138 3-to-8 decoder truth table, and discrete logic-gate decoders.
