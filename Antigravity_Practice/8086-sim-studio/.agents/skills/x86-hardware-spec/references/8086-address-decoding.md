# Intel 8086 I/O Address Decoding & Bus Interfacing

## 1. Bus Connection Modes

The 8086 has a 16-bit data bus (`D15–D0`) split into an **Even Bank** (`D7–D0`, enabled by `A0 = 0`) and an **Odd Bank** (`D15–D8`, enabled by `BHE# = 0`). 8-bit peripheral chips (8255A, 8253, 8259A) connect in one of three standard bus modes:

### Mode A: 8-Bit Contiguous Bus (8088 / Demuxed 8-Bit I/O)
- Data bus: `D7–D0`
- Register select lines: CPU `A0` → Chip `A0`, CPU `A1` → Chip `A1` (8259A uses `A0` only)
- Address step: **+1** (contiguous: e.g., `0300h, 0301h, 0302h, 0303h`)

### Mode B: 16-Bit 8086 Even Bank (`D7–D0`)
- Bank enable: CPU **`A0 = 0`** must participate in chip select (`CS#`)
- Register select lines: CPU `A1` → Chip `A0`, CPU `A2` → Chip `A1` (8259A uses CPU `A1` → Chip `A0`)
- Address step: **+2 even** (e.g., 4-port chip: `0300h, 0302h, 0304h, 0306h`; 2-port 8259A: `0020h, 0022h`)

### Mode C: 16-Bit 8086 Odd Bank (`D15–D8`)
- Bank enable: CPU **`BHE# = 0`** (and for byte I/O on odd ports, **`A0 = 1`**) must participate in chip select (`CS#`)
- Register select lines: CPU `A1` → Chip `A0`, CPU `A2` → Chip `A1` (8259A uses CPU `A1` → Chip `A0`)
- Address step: **+2 odd** (e.g., 4-port chip: `0301h, 0303h, 0305h, 0307h`; 2-port 8259A: `0021h, 0023h`)

## 2. 74LS138 3-to-8 Line Decoder

- **Enable condition (ALL three must be satisfied simultaneously)**:
  - `G1 = 1` (active HIGH)
  - `G2A# = 0` (active LOW)
  - `G2B# = 0` (active LOW)
- **Select inputs**: `C` (MSB, weight 4), `B` (weight 2), `A` (LSB, weight 1)
- **Active-low outputs**: `Y0#` through `Y7#`. When enabled, `Yk# = 0` where `k = 4*C + 2*B + A`; all other outputs are `1`. When disabled, all `Y0#..Y7# = 1`.

## 3. Discrete Logic-Gate Decoders

- **I/O Space Qualification**: On an 8086 in minimum mode, I/O cycles assert **`M/IO# = 0`** (whereas memory cycles assert `M/IO# = 1`).
- **Active-low `CS#` via NAND**: All upper decoded address bits (with NOT gates on any bit that must be `0`) plus inverted `M/IO#` (and inverted `A0` for even bank or inverted `BHE#` for odd bank) feed a multi-input NAND gate; output is `0` (`CS#` active) only when every required input matches.
- **Active-low `CS#` via OR**: All active-low match conditions (inverted `1`-bits, direct `0`-bits, direct `M/IO#`, direct `A0` for even bank, direct `BHE#` for odd bank) feed a multi-input OR gate; output is `0` (`CS#` active) only when all inputs are `0`.
- **Don't-Care Bits (`X`)**: Address lines neither decoded by the chip-select logic nor wired to the chip's internal register select pins (`A1, A0`) create mirror (foldback) addresses and are marked `X` in decoding tables.
