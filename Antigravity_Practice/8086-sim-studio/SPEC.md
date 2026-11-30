Build a complete, autonomous local study workbench called "8086 Live Hardware \& Interfacing Studio" using Python (FastAPI + SQLite) and a rich vanilla HTML/CSS/JS + interactive SVG/Canvas frontend (NO Node.js, NO npm, NO React build step).



Execute ALL phases autonomously without pausing for confirmation. Create the virtual environment, install dependencies, write all files, run pytest until 100% pass, launch the server to verify the UI and APIs work with zero console/runtime errors, and finish with a working `start.bat` launcher.



================================================================

PHASE 0: ANTIGRAVITY WORKSPACE SETUP (RULES \& AGENT SKILLS)

================================================================

1\. Create a Python virtual environment `.venv` and install: `fastapi`, `uvicorn`, `pytest`, `httpx`, `pywebview`.

2\. Create this folder structure using Antigravity workspace conventions:

&#x20;  - `.agents/rules/8086-studio-rules.md`

&#x20;  - `.agents/skills/x86-hardware-spec/SKILL.md`

&#x20;  - `.agents/skills/x86-hardware-spec/references/8255-ppi.md`

&#x20;  - `.agents/skills/x86-hardware-spec/references/8253-pit.md`

&#x20;  - `.agents/skills/x86-hardware-spec/references/8259-pic.md`

&#x20;  - `.agents/skills/x86-hardware-spec/references/8086-address-decoding.md`

&#x20;  - `backend/main.py`, `backend/db.py`

&#x20;  - `backend/sim/cpu\_emu.py`        (lightweight step-by-step 8086 + I/O bus interpreter)

&#x20;  - `backend/sim/peripherals.py`    (stateful 8255 PPI, 8253 PIT, 8259 PIC hardware models)

&#x20;  - `backend/sim/decoder\_lab.py`    (chip-select puzzle generator, SVG netlist builder, grader)

&#x20;  - `backend/sim/cmdbyte\_lab.py`    (command-byte encoder/decoder, timing/count math, drill grader)

&#x20;  - `backend/sim/lessons.py`        (interactive guided labs from 8086 basics up to 8259 PIC)

&#x20;  - `frontend/index.html`, `frontend/styles.css`, `frontend/app.js`, `frontend/svg\_diagrams.js`

&#x20;  - `tests/test\_peripherals.py`, `tests/test\_decoder.py`, `tests/test\_cpu\_emu.py`, `tests/test\_api.py`

&#x20;  - `exports/`

&#x20;  - `run.py` and `start.bat`



3\. Write `.agents/rules/8086-studio-rules.md` enforcing:

&#x20;  - Always check `.agents/skills/x86-hardware-spec/references/` before editing any bitfield, decoder math, or peripheral behavior.

&#x20;  - Standard Intel 8086 syntax (`emu8086` / MASM compatible, e.g., `MOV DX, 0306h`, `OUT DX, AL`).

&#x20;  - All simulator logic must be verified by `pytest` before modifying UI code.



4\. Populate `.agents/skills/x86-hardware-spec/SKILL.md` (with valid YAML frontmatter `name` and `description`) and its 4 `references/\*.md` files using these EXACT Intel datasheet specs:



&#x20;  \[8255A PPI]

&#x20;  - Chip A1,A0: 00=Port A, 01=Port B, 10=Port C, 11=Control Register (write-only).

&#x20;  - Mode Set (D7=1): D7=1 | D6-D5=Group A Mode (00=M0, 01=M1, 1x=M2) | D4=Port A (1=In, 0=Out) |

&#x20;    D3=Port C Upper PC7-PC4 (1=In, 0=Out) | D2=Group B Mode (0=M0, 1=M1) |

&#x20;    D1=Port B (1=In, 0=Out) | D0=Port C Lower PC3-PC0 (1=In, 0=Out).

&#x20;  - BSR (D7=0): D7=0 | D6-D4=000 | D3-D1=PC bit (000=PC0..111=PC7) | D0=(1=Set, 0=Reset).



&#x20;  \[8253 PIT]

&#x20;  - Chip A1,A0: 00=Counter 0, 01=Counter 1, 10=Counter 2, 11=Control Word (write-only).

&#x20;  - D7-D6 (SC1-SC0): 00=C0, 01=C1, 10=C2 (11 invalid on 8253).

&#x20;  - D5-D4 (RL1-RL0): 00=Latch, 01=LSB only, 10=MSB only, 11=LSB then MSB.

&#x20;  - D3-D1 (M2-M0): 000=Mode 0 (Interrupt on Terminal Count), 001=Mode 1 (One-Shot),

&#x20;                   x10=Mode 2 (Rate Generator), x11=Mode 3 (Square Wave),

&#x20;                   100=Mode 4 (SW Strobe), 101=Mode 5 (HW Strobe).

&#x20;  - D0 (BCD): 0=16-bit Binary (0000h means 65536), 1=4-decade BCD (0000h means 10000).

&#x20;  - Count formula: N = f\_in / f\_out = delay \* f\_in.



&#x20;  \[8259A PIC]

&#x20;  - Chip A0 ONLY (2 ports):

&#x20;    A0=0 -> ICW1 (D4=1), OCW2 (D4=0, D3=0), OCW3 (D4=0, D3=1).

&#x20;    A0=1 -> ICW2, ICW3 (only if SNGL=0), ICW4 (only if IC4=1), OCW1 (IMR).

&#x20;  - ICW1 (A0=0): D7-D5=000 | D4=1 | D3=LTIM (1=Level, 0=Edge) | D2=ADI (0) | D1=SNGL (1=Single, 0=Cascade) | D0=IC4 (1=ICW4 needed).

&#x20;  - ICW2 (A0=1): D7-D3=T7-T3 (vector base, multiple of 8) | D2-D0=000. IVT address for IRn = (BaseType + n) \* 4 in segment 0000h.

&#x20;  - ICW3 (A0=1, cascade only): Master = S7-S0 bitmask; Slave = 00000 + ID2-ID0.

&#x20;  - ICW4 (A0=1, IC4=1): D7-D5=000 | D4=SFNM | D3-D2=BUF,M/S | D1=AEOI | D0=uPM (1=8086).

&#x20;  - OCW1 (A0=1): IMR mask (1=masked/disabled, 0=enabled).

&#x20;  - OCW2 (A0=0): Non-specific EOI = 20h; Specific EOI = 60h + IR(0..7).



&#x20;  \[8086 ADDRESS DECODING]

&#x20;  - Mode A: 8-bit contiguous bus (CPU A0,A1 -> chip A0,A1; addresses step +1).

&#x20;  - Mode B: 16-bit 8086 Even Bank (D0-D7, A0=0 enables chip; CPU A1,A2 -> chip A0,A1; addresses step +2 even).

&#x20;  - Mode C: 16-bit 8086 Odd Bank (D8-D15, BHE#=0 \& A0=1; CPU A1,A2 -> chip A0,A1; addresses step +2 odd).

&#x20;  - 74LS138 active when G1=1, G2A#=0, G2B#=0; C,B,A select active-low Y0#..Y7#.

&#x20;  - Logic-gate decoders (NAND/OR/NOT + M/IO#=0).



================================================================

PHASE 1: LIVE SIMULATOR ENGINE \& HARDWARE LABS (backend/sim/)

================================================================

1\. `peripherals.py`:

&#x20;  - Real stateful Python models of the 8255A, 8253, and 8259A attached to configurable base port addresses and bus step (+1 or +2).

&#x20;  - Writing to 8255 Control/Ports updates live port directions, Port A/B/C pin values (8 LEDs / 8 toggle switches), and BSR bit changes.

&#x20;  - Writing to 8253 Control + LSB/MSB configures each counter, computes output frequency/period, and generates SVG timing waveform points for Modes 0-5.

&#x20;  - Writing to 8259 A0=0/A0=1 advances the ICW1->ICW2->(ICW3)->(ICW4) state machine, updates IMR/IRR/ISR registers, lets the user click "Trigger IR0..IR7" to fire a simulated interrupt, computes the exact IVT vector offset, and clears ISR upon receiving EOI (20h).



2\. `cpu\_emu.py`:

&#x20;  - Lightweight educational 8086 assembly step-debugger supporting:

&#x20;    Registers (AX/AH/AL, BX/BH/BL, CX/CH/CL, DX/DH/DL, SI, DI, SP, BP, FLAGS ZF/CF/SF/OF/IF), labels, stack (`PUSH`/`POP`), data/math (`MOV`, `XCHG`, `ADD`, `SUB`, `INC`, `DEC`, `MUL`, `DIV`, `AND`, `OR`, `XOR`, `NOT`, `SHL`, `SHR`, `ROL`, `ROR`, `CMP`), control flow (`JMP`, `JE/JZ`, `JNE/JNZ`, `JC`, `JNC`, `JG`, `JL`, `LOOP`, `CALL`, `RET`, `CLI`, `STI`, `IRET`, `NOP`, `HLT`), and Port I/O (`IN AL, imm8`, `IN AL, DX`, `OUT imm8, AL`, `OUT DX, AL`).

&#x20;  - Executes either "Step 1 Instruction" or "Run" (with loop guard) and returns full CPU register state, active address bus bits (A15..A0), which chip's `CS#` lit up, and updated 8255/8253/8259 hardware state after every step.



3\. `decoder\_lab.py` \& `cmdbyte\_lab.py`:

&#x20;  - \*\*Interactive Bus Explorer + Quiz\*\*: Flip A15..A0, BHE#, M/IO# switches on a live SVG 74LS138/gate schematic and immediately see which gates go HIGH/LOW, whether `CS#` activates (active-low green glow), and which internal chip register is selected! Plus a Quiz Mode that generates random 8-bit, Even-Bank, and Odd-Bank circuits and grades binary tables + hex addresses bit-by-bit.

&#x20;  - \*\*Command Byte Workbench + Speed Drills\*\*: Interactive D7..D0 bit toggles for 8255, 8253 (with live waveform preview \& count calculator), and 8259 (with live ICW sequence checklist \& IVT table), plus Encode/Decode drills with exact bit-diff explanations.



4\. `lessons.py`:

&#x20;  - 24 hands-on executable labs progressing from 8086 basics up to full 8259 PIC interfacing:

&#x20;    - Unit 1 (Basics): MOV/registers, ALU \& flags, loops/bit-masking, stack \& procedures.

&#x20;    - Unit 2 (8255 PPI): Mode 0 LED output, reading switches \& masking, BSR single-bit toggle, Port A->Port B copy loop.

&#x20;    - Unit 3 (8253 PIT): Mode 3 square wave setup, Mode 2 rate generator, LSB-then-MSB 16-bit reload, cascaded/long delay math.

&#x20;    - Unit 4 (8259 PIC): Single 8259 ICW1-ICW4 init, IMR masking/unmasking specific IR lines, IVT vector lookup, writing a complete ISR with PUSH/POP + EOI (20h) + IRET.

&#x20;    - Unit 5 (Integrated Boss Interfacing): Multi-chip circuits (8255 + 8253 + 8259 on custom decoded ports) verified by actually executing the user's code in `cpu\_emu.py` against the simulated hardware!

&#x20;  - Every lab has a "Export .asm" button saving emu8086-compatible code to `exports/`.



================================================================

PHASE 2: SQLITE PERSISTENCE, FASTAPI \& VISUAL FRONTEND

================================================================

1\. `backend/db.py`: SQLite (`studio\_progress.db`) storing mastery per topic, mistake logs, weak-bit analytics, and saved code per lab.

2\. `backend/main.py`: FastAPI endpoints serving `frontend/` and APIs for live simulation stepping, hardware state inspection, decoder puzzles, command-byte drills, labs, exports, and adaptive weak-spot drills.

3\. `frontend/`: Crisp dark-mode electronics lab aesthetic (high-contrast oscilloscope/logic-analyzer accents) with 5 tabs:

&#x20;  - \*\*Live 8086 + Hardware Simulator\*\*: Code editor on left (with Step / Run / Reset), live CPU register \& flag bank + active address bus LEDs (`A15..A0` + `CS#` indicator) in center, interactive Virtual Breadboard on right (8255 Port A/B/C LEDs \& clickable input switches, 8253 live Mode 0-5 SVG waveform, 8259 IRR/ISR/IMR LEDs + clickable "Fire IR0..IR7" buttons).

&#x20;  - \*\*Address \& Chip-Select Lab\*\*: Interactive SVG 74LS138 \& logic-gate schematic with live wire-state coloring (HIGH/LOW) + Quiz Mode with clickable 16-bit `0/1/X` matrix and "Walk Me Through It" step-by-step solver.

&#x20;  - \*\*Command Byte \& Timing Studio\*\*: Clickable D7..D0 switchboards for 8255/8253/8259, live 8253 waveform \& count calculator, 8259 ICW1-ICW4 wizard, and Encode/Decode drill mode.

&#x20;  - \*\*Guided Coding Labs (Basics -> 8259)\*\*: All 24 labs with live "Run \& Verify on Virtual Chips" grading + hints + reference solution + `.asm` export.

&#x20;  - \*\*Progress \& Weak Spots\*\*: Mastery breakdown and 1-click targeted review of missed topics.



================================================================

PHASE 3: TESTS, LAUNCHER \& FULL VERIFICATION

================================================================

1\. Write thorough `pytest` tests in `tests/` verifying:

&#x20;  - Canonical 8255, 8253, 8259 control words \& state machines (including BSR, 8253 LSB/MSB reload, 8259 ICW1-ICW4 + EOI clearing ISR).

&#x20;  - 74LS138 and logic-gate decoding across 8-bit (+1), 8086 Even Bank (+2 even), and 8086 Odd Bank (+2 odd).

&#x20;  - `cpu\_emu.py` executing real 8086 interfacing programs that configure an 8255, light LEDs, configure an 8253, and initialize/EOI an 8259.

&#x20;  - FastAPI endpoint tests via `TestClient`.

2\. Create `run.py` running uvicorn on port `8088` (or next free port) and launching a desktop window via `pywebview` (auto-falling back to the default browser if needed).

3\. Create `start.bat` (Windows) activating `.venv` and running `python run.py`.

4\. Run `pytest` until 100% pass, start the server briefly to verify the app renders and API calls succeed cleanly, then stop the test server and summarize how to run `.\\start.bat`.

