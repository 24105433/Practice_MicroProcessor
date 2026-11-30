# 8086 Live Hardware & Interfacing Studio — Workspace Rules

1. **Datasheet First**: Always check `.agents/skills/x86-hardware-spec/references/` (`8255-ppi.md`, `8253-pit.md`, `8259-pic.md`, `8086-address-decoding.md`) before editing any control-word bitfield, address decoder equation, or peripheral state machine.
2. **Standard Intel 8086 Syntax**: All assembly examples, lab starter templates, reference solutions, and `.asm` exports MUST use standard Intel 8086 syntax compatible with `emu8086` and MASM (e.g., `MOV DX, 0306h`, `MOV AL, 80h`, `OUT DX, AL`). Hex literals starting with `A-F` must have a leading `0` (e.g., `0A0h`, `0FFh`).
3. **Simulator Verification Before UI**: All simulator, peripheral, decoder, command-byte, and CPU emulator logic under `backend/sim/` MUST be verified with `pytest` passing 100% before modifying or integrating frontend UI code.
4. **No Node.js Build Chain**: The frontend must remain pure vanilla HTML, CSS, JavaScript, and inline SVG/Canvas with zero npm/Node.js build steps.
5. **Exact Hardware Fidelity**:
   - 8255A: Control register is write-only; D7=1 selects Mode Set, D7=0 selects Port C BSR.
   - 8253: Counter count `0000h` represents 65536 in binary mode and 10000 in BCD mode; SC=11 is invalid on 8253.
   - 8259A: Only uses A0 (two I/O ports); ICW3 is written only when `SNGL=0`, ICW4 only when `IC4=1`; Non-specific EOI is `20h`, Specific EOI is `60h + IR`.
   - 8086 Bus Decoding: Strictly distinguish 8-bit contiguous (+1), 16-bit Even Bank (+2 even, `A0=0`), and 16-bit Odd Bank (+2 odd, `BHE#=0` & `A0=1`).
