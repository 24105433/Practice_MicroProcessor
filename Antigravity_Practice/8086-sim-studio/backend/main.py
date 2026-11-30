"""
FastAPI backend for 8086 Live Hardware & Interfacing Studio.

Serves the vanilla HTML/CSS/JS frontend and exposes REST APIs for:
- Live 8086 CPU + 8255/8253/8259 Virtual Breadboard simulation
- Interactive Address & Chip-Select Lab + Quiz
- Command Byte & Timing Studio + Speed Drills
- 24 Guided Coding Labs with virtual-chip grading & .asm export
- SQLite Mastery & Adaptive Weak-Spot Analytics
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.db import DEFAULT_DB_PATH, ProgressDB
from backend.sim.cmdbyte_lab import (
    calculate_8253_count,
    decode_8253_control,
    decode_8255_control,
    decode_8259_words,
    generate_drill,
    grade_drill,
)
from backend.sim.cpu_emu import AssemblyError, CPU8086
from backend.sim.decoder_lab import (
    evaluate_circuit,
    generate_puzzle,
    get_explorer_presets,
    grade_puzzle,
)
from backend.sim.lessons import (
    LABS,
    format_emu8086_export,
    get_lab,
    list_labs,
    run_and_verify_lab,
)


ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
EXPORTS_DIR = ROOT_DIR / "exports"

SIM_PRESET_PROGRAMS: list[dict[str, str]] = [
    {
        "id": "demo_all_chips",
        "title": "All-3-Chips Live Demo (8255 + 8253 + 8259)",
        "code": """; 8086 Live Hardware Demo: Bring up 8255A, 8253, and 8259A
; Default Even-Bank Ports:
;   8255A PPI: PA=0300h, PB=0302h, PC=0304h, CTRL=0306h
;   8253  PIT: C0=0310h, C1=0312h, C2=0314h, CTRL=0316h (1 MHz)
;   8259A PIC: A0=0 -> 0020h, A0=1 -> 0022h

CLI

; 1) 8255A: Mode 0, PA=Out, PB=Out, PC=Out (80h)
MOV DX, 0306h
MOV AL, 80h
OUT DX, AL
MOV DX, 0300h
MOV AL, 0AAh        ; Alternating LEDs on Port A
OUT DX, AL
MOV DX, 0306h
MOV AL, 0Bh         ; BSR: Set PC5
OUT DX, AL
MOV AL, 01h         ; BSR: Set PC0
OUT DX, AL

; 2) 8253 PIT: Counter 0, Mode 3 Square Wave, 1 kHz (N=1000 = 03E8h)
MOV DX, 0316h
MOV AL, 36h
OUT DX, AL
MOV DX, 0310h
MOV AL, 0E8h        ; LSB
OUT DX, AL
MOV AL, 03h         ; MSB
OUT DX, AL

; 3) 8259A PIC: Single, Edge, ICW4, Vector Base 40h, Unmask IR0 & IR2
MOV AL, 13h         ; ICW1
OUT 20h, AL
MOV AL, 40h         ; ICW2 (base 40h -> IVT 0000:0100h)
OUT 22h, AL
MOV AL, 01h         ; ICW4 (8086 Normal EOI)
OUT 22h, AL
MOV AL, 0FAh        ; OCW1 IMR: 1111_1010b (enable IR0 & IR2)
OUT 22h, AL

STI
HLT
""",
    },
    {
        "id": "demo_switch_mirror",
        "title": "8255A Read Switches (PA) -> Mirror & Mask to PB",
        "code": """; Click Port A switches on the Virtual Breadboard, then Run!
MOV DX, 0306h
MOV AL, 90h         ; Mode 0: PA=Input, PB=Output, PC=Output
OUT DX, AL

MOV DX, 0300h
IN AL, DX           ; Read live Port A switches
MOV BL, AL
NOT AL              ; Invert pattern onto Port B LEDs
MOV DX, 0302h
OUT DX, AL

AND BL, 0Fh         ; Lower nibble to Port C
MOV AL, BL
MOV DX, 0304h
OUT DX, AL
HLT
""",
    },
    {
        "id": "demo_8259_isr",
        "title": "8259A Interrupt + ISR with EOI (20h)",
        "code": """; Run to initialize 8259A, then click 'Fire IR0' on the Virtual Breadboard!
CLI
MOV DX, 0306h
MOV AL, 80h
OUT DX, AL

MOV AL, 13h         ; ICW1: Edge, Single, IC4=1
OUT 20h, AL
MOV AL, 40h         ; ICW2: Vector Base 40h
OUT 22h, AL
MOV AL, 01h         ; ICW4: 8086 Normal EOI
OUT 22h, AL
MOV AL, 0FEh        ; Unmask IR0 only
OUT 22h, AL
STI
HLT

MY_ISR:
    PUSH AX
    PUSH DX
    MOV DX, 0300h
    MOV AL, 0F0h
    OUT DX, AL
    MOV AL, 20h     ; Non-Specific EOI clears ISR bit 0
    OUT 20h, AL
    POP DX
    POP AX
    IRET
""",
    },
]


# =====================================================================
# PYDANTIC REQUEST MODELS
# =====================================================================

class SimCodeReq(BaseModel):
    code: str
    reset_hardware: bool = True
    max_steps: int = Field(default=5000, ge=1, le=20000)


class SimStepReq(BaseModel):
    code: str | None = None


class SimConfigReq(BaseModel):
    ppi_base: int | None = None
    ppi_step: int | None = None
    pit_base: int | None = None
    pit_step: int | None = None
    pit_clock_hz: float | None = None
    pic_base: int | None = None
    pic_step: int | None = None


class PPIInputReq(BaseModel):
    port: str = "A"
    bit: int | None = None
    high: bool | None = None
    value: int | None = None


class PICTriggerReq(BaseModel):
    ir: int = Field(ge=0, le=7)
    invoke_isr_label: str | None = None


class PICEoiReq(BaseModel):
    word: int = 0x20


class DecoderEvalReq(BaseModel):
    circuit: dict[str, Any]
    address: int = Field(ge=0, le=0xFFFF)
    bhe_n: int = Field(default=1, ge=0, le=1)
    mio_n: int = Field(default=0, ge=0, le=1)


class DecoderQuizNewReq(BaseModel):
    bus_mode: str | None = None
    topology: str | None = None
    chip: str | None = None
    allow_partial: bool = False


class DecoderQuizGradeReq(BaseModel):
    puzzle_id: str
    bits: list[str]
    ports: list[str]


class Decode8255Req(BaseModel):
    byte: int = Field(ge=0, le=255)


class Decode8253Req(BaseModel):
    byte: int = Field(ge=0, le=255)
    clock_hz: float = 1_000_000.0
    reload_raw: int = Field(default=1000, ge=0, le=0xFFFF)


class Calc8253Req(BaseModel):
    clock_hz: float = 1_000_000.0
    target_freq_hz: float | None = None
    target_delay_ms: float | None = None
    bcd: bool = False


class Decode8259Req(BaseModel):
    icw1: int = 0x13
    icw2: int = 0x20
    icw3: int = 0x04
    icw4: int = 0x01
    ocw1: int = 0x00
    ocw2: int = 0x20
    is_master: bool = True


class DrillNewReq(BaseModel):
    chip: str | None = None
    direction: str | None = None


class DrillGradeReq(BaseModel):
    drill_id: str
    answer: str


class LabCodeReq(BaseModel):
    code: str


class TargetedDrillReq(BaseModel):
    topic: str | None = None


# =====================================================================
# APP FACTORY (allows clean isolated DB during pytest)
# =====================================================================

def create_app(
    db_path: Path | str = DEFAULT_DB_PATH,
    exports_dir: Path | str = EXPORTS_DIR,
) -> FastAPI:
    app = FastAPI(title="8086 Live Hardware & Interfacing Studio", version="1.0.0")

    exports_path = Path(exports_dir)
    db = ProgressDB(db_path=db_path)
    live_cpu = CPU8086()
    live_cpu.load_program(SIM_PRESET_PROGRAMS[0]["code"])

    # In-memory caches for active generated puzzles/drills (bounded)
    active_puzzles: dict[str, dict[str, Any]] = {}
    active_drills: dict[str, dict[str, Any]] = {}

    # Mount static frontend assets
    if FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "labs_count": len(LABS)}

    # -----------------------------------------------------------------
    # LIVE SIMULATOR ENDPOINTS
    # -----------------------------------------------------------------
    @app.get("/api/sim/state")
    def sim_state() -> dict[str, Any]:
        st = live_cpu.get_state()
        st["source"] = live_cpu.source
        st["presets"] = SIM_PRESET_PROGRAMS
        return st

    @app.post("/api/sim/load")
    def sim_load(req: SimCodeReq) -> dict[str, Any]:
        try:
            meta = live_cpu.load_program(req.code, reset_hardware=req.reset_hardware)
            st = live_cpu.get_state()
            st["loaded"] = meta
            return st
        except AssemblyError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/sim/step")
    def sim_step(req: SimStepReq) -> dict[str, Any]:
        try:
            if req.code is not None and req.code != live_cpu.source:
                live_cpu.load_program(req.code, reset_hardware=True)
            return live_cpu.step()
        except AssemblyError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/sim/run")
    def sim_run(req: SimCodeReq) -> dict[str, Any]:
        try:
            live_cpu.load_program(req.code, reset_hardware=req.reset_hardware)
            return live_cpu.run(max_steps=req.max_steps)
        except AssemblyError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/sim/reset")
    def sim_reset() -> dict[str, Any]:
        live_cpu.reset_all(preserve_inputs=True)
        if live_cpu.source:
            try:
                live_cpu.load_program(live_cpu.source, reset_hardware=False)
            except AssemblyError:
                pass
        return live_cpu.get_state()

    @app.post("/api/sim/config")
    def sim_config(req: SimConfigReq) -> dict[str, Any]:
        live_cpu.bus.configure(
            ppi_base=req.ppi_base,
            ppi_step=req.ppi_step,
            pit_base=req.pit_base,
            pit_step=req.pit_step,
            pit_clock_hz=req.pit_clock_hz,
            pic_base=req.pic_base,
            pic_step=req.pic_step,
        )
        return live_cpu.get_state()

    @app.post("/api/sim/ppi/input")
    def sim_ppi_input(req: PPIInputReq) -> dict[str, Any]:
        try:
            if req.value is not None:
                live_cpu.bus.ppi.set_input_byte(req.port, req.value)
            elif req.bit is not None and req.high is not None:
                live_cpu.bus.ppi.set_input_pin(req.port, req.bit, req.high)
            else:
                raise ValueError("Provide either 'value' or ('bit' and 'high')")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return live_cpu.get_state()

    @app.post("/api/sim/pic/trigger")
    def sim_pic_trigger(req: PICTriggerReq) -> dict[str, Any]:
        res = live_cpu.bus.pic.trigger_ir(req.ir, cpu_if=bool(live_cpu.flags["IF"]))
        isr_ran = False
        if res["accepted"] and req.invoke_isr_label:
            if req.invoke_isr_label.upper() in live_cpu.labels:
                live_cpu.invoke_isr(req.invoke_isr_label)
                live_cpu.run(max_steps=500)
                isr_ran = True
        st = live_cpu.get_state()
        st["trigger_result"] = res
        st["isr_executed"] = isr_ran
        return st

    @app.post("/api/sim/pic/eoi")
    def sim_pic_eoi(req: PICEoiReq) -> dict[str, Any]:
        live_cpu.bus.pic.write_offset(0, req.word & 0xFF)
        return live_cpu.get_state()

    # -----------------------------------------------------------------
    # ADDRESS & CHIP-SELECT LAB ENDPOINTS
    # -----------------------------------------------------------------
    @app.get("/api/decoder/presets")
    def decoder_presets() -> dict[str, Any]:
        presets = get_explorer_presets()
        return {"presets": presets}

    @app.post("/api/decoder/evaluate")
    def decoder_evaluate(req: DecoderEvalReq) -> dict[str, Any]:
        try:
            ev = evaluate_circuit(req.circuit, req.address, bhe_n=req.bhe_n, mio_n=req.mio_n)
            return {"evaluation": ev}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/decoder/quiz/new")
    def decoder_quiz_new(req: DecoderQuizNewReq) -> dict[str, Any]:
        puzzle = generate_puzzle(
            bus_mode=req.bus_mode,
            topology=req.topology,
            chip=req.chip,
            allow_partial=req.allow_partial,
        )
        active_puzzles[puzzle["id"]] = puzzle
        if len(active_puzzles) > 100:
            active_puzzles.pop(next(iter(active_puzzles)))
        return {"puzzle": puzzle}

    @app.post("/api/decoder/quiz/grade")
    def decoder_quiz_grade(req: DecoderQuizGradeReq) -> dict[str, Any]:
        puzzle = active_puzzles.get(req.puzzle_id)
        if not puzzle:
            raise HTTPException(status_code=404, detail="Quiz puzzle not found or expired; generate a new quiz.")
        result = grade_puzzle(puzzle, req.bits, req.ports)
        topic = f"decoder_{puzzle['bus_mode']}_{puzzle['topology']}"
        db.record_attempt(
            topic=topic,
            passed=result["passed"],
            category="decoder",
            prompt=puzzle["title"],
            expected=",".join(p["hex"] for p in puzzle["ports"]),
            submitted=",".join(req.ports),
            wrong_bits=result["wrong_bits"],
        )
        return {"result": result}

    # -----------------------------------------------------------------
    # COMMAND BYTE & TIMING STUDIO ENDPOINTS
    # -----------------------------------------------------------------
    @app.post("/api/cmdbyte/decode/8255")
    def api_decode_8255(req: Decode8255Req) -> dict[str, Any]:
        return decode_8255_control(req.byte)

    @app.post("/api/cmdbyte/decode/8253")
    def api_decode_8253(req: Decode8253Req) -> dict[str, Any]:
        return decode_8253_control(req.byte, clock_hz=req.clock_hz, reload_raw=req.reload_raw)

    @app.post("/api/cmdbyte/calc/8253")
    def api_calc_8253(req: Calc8253Req) -> dict[str, Any]:
        try:
            return calculate_8253_count(
                clock_hz=req.clock_hz,
                target_freq_hz=req.target_freq_hz,
                target_delay_ms=req.target_delay_ms,
                bcd=req.bcd,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    @app.post("/api/cmdbyte/decode/8259")
    def api_decode_8259(req: Decode8259Req) -> dict[str, Any]:
        return decode_8259_words(
            icw1=req.icw1,
            icw2=req.icw2,
            icw3=req.icw3,
            icw4=req.icw4,
            ocw1=req.ocw1,
            ocw2=req.ocw2,
            is_master=req.is_master,
        )

    @app.post("/api/cmdbyte/drill/new")
    def api_drill_new(req: DrillNewReq) -> dict[str, Any]:
        drill = generate_drill(chip=req.chip, direction=req.direction)
        active_drills[drill["id"]] = drill
        if len(active_drills) > 100:
            active_drills.pop(next(iter(active_drills)))
        # Hide exact solution fields in client payload while keeping choices/prompt
        public = {
            "id": drill["id"],
            "chip": drill["chip"],
            "topic": drill["topic"],
            "direction": drill["direction"],
            "prompt": drill["prompt"],
            "choices": drill.get("choices"),
            "bit_labels": drill.get("bit_labels"),
        }
        return {"drill": public}

    @app.post("/api/cmdbyte/drill/grade")
    def api_drill_grade(req: DrillGradeReq) -> dict[str, Any]:
        drill = active_drills.get(req.drill_id)
        if not drill:
            raise HTTPException(status_code=404, detail="Drill not found; generate a new drill.")
        res = grade_drill(drill, req.answer)
        db.record_attempt(
            topic=drill["topic"],
            passed=res["correct"],
            category=f"cmdbyte_{drill['chip']}",
            prompt=drill["prompt"],
            expected=res["expected"],
            submitted=res["submitted"],
            wrong_bits=res["wrong_bits"],
        )
        return {"result": res}

    # -----------------------------------------------------------------
    # GUIDED CODING LABS (24 LABS) + EXPORT
    # -----------------------------------------------------------------
    @app.get("/api/labs")
    def api_list_labs() -> dict[str, Any]:
        prog = db.get_all_lab_progress()
        items = []
        for summary in list_labs():
            lp = prog.get(summary["id"], {})
            items.append({
                **summary,
                "passed": lp.get("passed", False),
                "attempts": lp.get("attempts", 0),
            })
        return {"labs": items}

    @app.get("/api/labs/{lab_id}")
    def api_get_lab(lab_id: str) -> dict[str, Any]:
        try:
            lab = get_lab(lab_id)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Lab '{lab_id}' not found")
        detail = lab.to_detail()
        saved = db.get_lab_saved_code(lab_id)
        detail["saved_code"] = saved if saved is not None else lab.starter_code
        prog = db.get_all_lab_progress().get(lab_id, {})
        detail["passed"] = prog.get("passed", False)
        detail["attempts"] = prog.get("attempts", 0)
        return {"lab": detail}

    @app.post("/api/labs/{lab_id}/save")
    def api_save_lab(lab_id: str, req: LabCodeReq) -> dict[str, Any]:
        try:
            get_lab(lab_id)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Lab '{lab_id}' not found")
        db.save_lab_progress(lab_id, req.code, passed=None)
        return {"saved": True, "lab_id": lab_id}

    @app.post("/api/labs/{lab_id}/verify")
    def api_verify_lab(lab_id: str, req: LabCodeReq) -> dict[str, Any]:
        try:
            lab = get_lab(lab_id)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Lab '{lab_id}' not found")

        res = run_and_verify_lab(lab_id, req.code)
        db.save_lab_progress(lab_id, req.code, passed=res.passed)
        failed_labels = [c["label"] for c in res.checks if not c["passed"]]
        db.record_attempt(
            topic=lab.topic,
            passed=res.passed,
            category="lab",
            prompt=f"Lab {lab.number}: {lab.title}",
            expected="All hardware checks pass",
            submitted="; ".join(failed_labels) if failed_labels else "PASSED",
            wrong_bits=[],
        )
        return {
            "passed": res.passed,
            "checks": res.checks,
            "error": res.error,
            "state": res.state,
        }

    @app.post("/api/labs/{lab_id}/export")
    def api_export_lab(lab_id: str, req: LabCodeReq) -> dict[str, Any]:
        try:
            lab = get_lab(lab_id)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Lab '{lab_id}' not found")
        exports_path.mkdir(parents=True, exist_ok=True)
        filename = f"lab_{lab.number:02d}_{lab.id}.asm"
        asm_text = format_emu8086_export(lab, req.code)
        out_path = exports_path / filename
        out_path.write_text(asm_text, encoding="utf-8")
        return {
            "exported": True,
            "filename": filename,
            "path": str(out_path),
            "content": asm_text,
        }

    # -----------------------------------------------------------------
    # PROGRESS & ADAPTIVE WEAK-SPOT ANALYTICS
    # -----------------------------------------------------------------
    @app.get("/api/progress")
    def api_progress() -> dict[str, Any]:
        return db.get_dashboard(total_labs=len(LABS))

    @app.post("/api/progress/targeted-drill")
    def api_targeted_drill(req: TargetedDrillReq) -> dict[str, Any]:
        dash = db.get_dashboard(total_labs=len(LABS))
        topic = req.topic
        if not topic and dash["weakest_topics"]:
            topic = dash["weakest_topics"][0]["topic"]
        topic = topic or "8255_mode_set"

        if topic.startswith("decoder_"):
            parts = topic.split("_")
            mode = parts[1] if len(parts) > 1 and parts[1] in ("8bit", "even", "odd") else None
            topo = parts[2] if len(parts) > 2 and parts[2] in ("74ls138", "nand", "or") else None
            puzzle = generate_puzzle(bus_mode=mode, topology=topo)
            active_puzzles[puzzle["id"]] = puzzle
            return {"kind": "decoder", "topic": topic, "puzzle": puzzle}

        chip = "8255"
        if "8253" in topic:
            chip = "8253"
        elif "8259" in topic:
            chip = "8259"
        drill = generate_drill(chip=chip, direction="encode")
        active_drills[drill["id"]] = drill
        return {
            "kind": "cmdbyte",
            "topic": topic,
            "chip": chip,
            "drill": {
                "id": drill["id"],
                "chip": drill["chip"],
                "topic": drill["topic"],
                "direction": drill["direction"],
                "prompt": drill["prompt"],
                "bit_labels": drill.get("bit_labels"),
            },
        }

    @app.post("/api/progress/reset")
    def api_progress_reset() -> dict[str, Any]:
        db.reset_progress()
        return {"reset": True}

    return app


app = create_app()
