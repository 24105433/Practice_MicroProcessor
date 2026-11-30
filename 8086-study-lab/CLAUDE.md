# 8086 Microprocessor & Interfacing Lab

Local study workbench for 8086 assembly and 8255/8253/8259 interfacing.
Python (FastAPI + SQLite) backend, vanilla HTML/CSS/JS + inline SVG frontend. No Node, no build step.

## Hardware facts

**Load the `x86-interfacing-spec` skill before touching any bitfield, address rule, checker, test, or UI
explanation.** Its `references/*.md` files are the single source of truth. Canonical values locked by
tests: 8255 `80h`/`9Bh`/BSR `09h`; 8253 `34h`/`36h`/`B6h`; 8259 `13h`/`11h`/`01h`/`20h`; IVT = (base+n)*4;
8-bit bus step +1, 8086 even/odd bank step +2.

## Layout

- `app/engine/control_words.py` — every control word is a table of `Field`s; encode/decode/explain/diff,
  drills and the UI sandbox all derive from it. Add a word = add a `Word` to `WORDS`.
- `app/engine/address_decoder.py` — `random_spec()` → `build_problem(spec)` → table, registers, schematic
  netlist, steps. Problems are regenerated from `(difficulty, chip, bus, method, seed)` for grading.
- `app/engine/asm_sim.py` — small 8086 interpreter (flat memory). Used by checkers for registers, vars,
  ordered OUT writes, IVT entries, and running ISRs from their label (`entry=`).
- `app/engine/asm_curriculum.py` — 30 lessons; `check_program(code, checks)` is shared with boss challenges.
- `app/engine/boss_challenges.py` — 8 challenges; stage-3 port addresses come from the stage-1 decoder.
- `app/db.py` — SQLite (`study_progress.db`, override with `STUDY_DB`).
- `app/main.py` — FastAPI routes; `EXPORT_DIR` overrides `exports/`.
- `app/static/` — `index.html`, `styles.css`, `app.js` (SVG schematic renderer, all views).

## Commands

- Run: `start.bat` (or `.venv\Scripts\python run.py`, add `--browser` to skip the native window)
- Test: `.venv\Scripts\python -m pytest`

## Rules

- Every lesson's reference solution must pass its checker and its starter must fail (tested).
- Keep hex in assembly with a leading 0 when it starts with a letter (`0B6h`).
- Ports above `0FFh` must go through `DX`; the simulator raises an error otherwise.
