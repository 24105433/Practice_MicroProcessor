# 8086 I/O Address Decoding & Chip Select

The 8086 I/O space uses A15-A0 (64K ports) with **M/IO# = 0** for I/O cycles.
Ports at or below `0FFh` may use the direct form `OUT 80h, AL`; ports above
`0FFh` must use `MOV DX, port` / `OUT DX, AL`.

## Wiring modes

| Mode | Data bus | Chip enable | CPU → chip register lines | Step | Example (8255) |
|---|---|---|---|---|---|
| 8-bit contiguous bus | D7-D0 | CS# decode only | A1→A1, A0→A0 | +1 | 80h, 81h, 82h, 83h |
| 8086 even bank | D7-D0 | A0 = 0 is part of decode | A2→A1, A1→A0 | +2 (even) | 80h, 82h, 84h, 86h |
| 8086 odd bank | D15-D8 | BHE# = 0 and A0 = 1 | A2→A1, A1→A0 | +2 (odd) | 81h, 83h, 85h, 87h |

The 8259 has only one register-select pin (A0), so it uses one line:
8-bit bus CPU A0 → chip A0 (step +1); even/odd bank CPU A1 → chip A0 (step +2).

## 74LS138 3-to-8 decoder

- Enabled when G1 = 1 AND G2A# = 0 AND G2B# = 0.
- Inputs C (MSB), B, A (LSB) select output Yn#, which goes low; all others
  stay high.
- Typical 8086 I/O hookup: M/IO# → G2A# (I/O cycle = 0), higher address lines
  through a gate to G1 / G2B#, three address lines to C/B/A, Yn# → chip CS#.

## Logic-gate decoding

A NAND gate outputs 0 only when all of its inputs are 1, so address lines that
must be 0 go through inverters first. The gate output is the chip's active-low
CS#. M/IO# must be 0 (inverted into the NAND) for an I/O-mapped device.

## Address table

For every problem, produce the 16-bit table A15 → A0:

- `1` / `0` = fixed by the decoder (or by A0/BHE# banking)
- `RS` = register select line wired to the chip
- `X` = not decoded (don't care)

Primary addresses take every X = 0. Each X bit doubles the number of
**aliases** (foldback addresses): with k don't-care bits there are 2^k copies
of the device. The alias range runs from the address with all X = 0 to the
address with all X = 1.
