"""FastAPI server for the 8086 Microprocessor & Interfacing Lab."""
from __future__ import annotations

import os
import random
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db
from .engine import address_decoder as ad
from .engine import asm_curriculum as cur
from .engine import boss_challenges as boss
from .engine import control_words as cw

ROOT = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"


def export_dir() -> Path:
    return Path(os.environ.get("EXPORT_DIR", ROOT / "exports"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="8086 Microprocessor & Interfacing Lab", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# ---------------------------------------------------------------- control words
class EncodeReq(BaseModel):
    kind: str
    fields: dict[str, int]


class DecodeReq(BaseModel):
    kind: str
    value: str | int


@app.get("/api/words")
def words() -> list[dict[str, Any]]:
    return cw.all_words_json()


@app.post("/api/words/encode")
def words_encode(req: EncodeReq) -> dict[str, Any]:
    try:
        v = cw.encode(req.kind, req.fields)
    except cw.ControlWordError as e:
        raise HTTPException(400, str(e)) from e
    return {"value": v, "hex": f"{v:02X}h", "bin": f"{v:08b}", "explain": cw.explain(req.kind, v),
            "summary": cw.describe(req.kind, v)}


@app.post("/api/words/decode")
def words_decode(req: DecodeReq) -> dict[str, Any]:
    try:
        v = cw.parse_hex(req.value)
        fields = cw.decode(req.kind, v)
    except (cw.ControlWordError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    return {"value": v, "hex": f"{v:02X}h", "bin": f"{v:08b}", "fields": fields, "explain": cw.explain(req.kind, v),
            "summary": cw.describe(req.kind, v)}


class CountReq(BaseModel):
    f_clk: float
    f_out: Optional[float] = None
    delay_s: Optional[float] = None
    bcd: bool = False


@app.post("/api/pit/count")
def pit_count(req: CountReq) -> dict[str, Any]:
    try:
        return cw.pit_count(req.f_clk, req.f_out, req.delay_s, req.bcd)
    except cw.ControlWordError as e:
        raise HTTPException(400, str(e)) from e


class PicSeqReq(BaseModel):
    level: bool = False
    single: bool = True
    base_type: int = 0x08
    slave_irs: list[int] = Field(default_factory=list)
    slave_id: Optional[int] = None
    sfnm: bool = False
    buf: int = 0
    aeoi: bool = False
    enabled_irs: Optional[list[int]] = None
    cmd_port: Optional[str] = None
    data_port: Optional[str] = None


@app.post("/api/pic/sequence")
def pic_sequence(req: PicSeqReq) -> dict[str, Any]:
    try:
        cmd = cw.parse_hex(req.cmd_port) if req.cmd_port else None
        data = cw.parse_hex(req.data_port) if req.data_port else None
        seq = cw.pic_sequence(req.level, req.single, req.base_type, req.slave_irs, req.slave_id, req.sfnm, req.buf,
                              req.aeoi, req.enabled_irs, cmd, data)
    except (cw.ControlWordError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    ivt = [cw.pic_ivt(req.base_type, i) for i in range(8)]
    return {"sequence": seq, "ivt": ivt}


@app.get("/api/pic/ivt")
def pic_ivt(base: str, ir: int) -> dict[str, Any]:
    try:
        return cw.pic_ivt(cw.parse_hex(base), ir)
    except (cw.ControlWordError, ValueError) as e:
        raise HTTPException(400, str(e)) from e


# ---------------------------------------------------------------- drills
@app.get("/api/drill")
def drill(chip: Optional[str] = None, mode: Optional[str] = None, kind: Optional[str] = None) -> dict[str, Any]:
    if chip and chip not in cw.DRILL_KINDS:
        raise HTTPException(400, "chip must be 8255, 8253 or 8259")
    if mode and mode not in ("encode", "decode"):
        raise HTTPException(400, "mode must be encode or decode")
    if kind and kind not in cw.WORDS:
        raise HTTPException(400, "unknown kind")
    return cw.make_drill(chip, mode, kind)


class DrillGradeReq(BaseModel):
    kind: str
    mode: str
    value: int
    answer: Any = None
    elapsed_s: Optional[float] = None


@app.post("/api/drill/grade")
def drill_grade(req: DrillGradeReq) -> dict[str, Any]:
    if req.kind not in cw.WORDS or req.mode not in ("encode", "decode") or not 0 <= req.value <= 0xFF:
        raise HTTPException(400, "bad drill")
    res = cw.grade_drill(req.kind, req.mode, req.value, req.answer)
    word = cw.WORDS[req.kind]
    db.record_attempt("drill", word.chip, req.kind, res["correct"],
                      {"mode": req.mode, "value": f"{req.value:02X}h", "answer": req.answer, "name": word.name,
                       "message": res["message"]})
    return res


# ---------------------------------------------------------------- address decoding
def _public_problem(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "spec": {k: p["spec"].get(k) for k in ("difficulty", "seed", "bus", "method")},
        "params": p["params"], "schematic": p["schematic"], "bus": p["bus"], "method": p["method"],
        "devices": [{"index": d["index"], "chip": d["chip"], "title": d["title"], "label": d["label"],
                     "bus": d["bus"], "bus_label": d["bus_label"], "data": d["data"], "rs": d["rs"],
                     "registers": [{"id": r["id"], "name": r["name"]} for r in d["registers"]]}
                    for d in p["devices"]],
    }


def _problem(difficulty, chip, bus, method, seed) -> dict[str, Any]:
    try:
        p = ad.generate_problem(difficulty, chip, bus, method, seed)
    except ad.DecoderError as e:
        raise HTTPException(400, str(e)) from e
    p["params"] = {"difficulty": difficulty, "chip": chip, "bus": bus, "method": method, "seed": p["spec"]["seed"]}
    return p


@app.get("/api/decoder/problem")
def decoder_problem(difficulty: str = "beginner", chip: Optional[str] = None, bus: Optional[str] = None,
                    method: Optional[str] = None, seed: Optional[int] = None) -> dict[str, Any]:
    return _public_problem(_problem(difficulty, chip, bus, method, seed))


class DecoderParams(BaseModel):
    difficulty: str = "beginner"
    chip: Optional[str] = None
    bus: Optional[str] = None
    method: Optional[str] = None
    seed: int


class DecoderGradeReq(BaseModel):
    params: DecoderParams
    bits: Optional[list[str]] = None
    addresses: Optional[dict[str, str]] = None


@app.post("/api/decoder/solution")
def decoder_solution(params: DecoderParams) -> dict[str, Any]:
    p = _problem(params.difficulty, params.chip, params.bus, params.method, params.seed)
    return {"devices": p["devices"]}


@app.post("/api/decoder/grade")
def decoder_grade(req: DecoderGradeReq) -> dict[str, Any]:
    pa = req.params
    p = _problem(pa.difficulty, pa.chip, pa.bus, pa.method, pa.seed)
    try:
        res = ad.grade(p, req.bits, req.addresses)
    except ad.DecoderError as e:
        raise HTTPException(400, str(e)) from e
    dev = p["devices"][0]
    db.record_attempt("decoder", "decoding", f"decoder_{pa.difficulty}", res["correct"],
                      {"chip": dev["chip"], "bus": dev["bus"], "method": p["method"], "seed": pa.seed,
                       "message": "; ".join(w["message"] for part in ("bits", "addresses") if res.get(part)
                                            for w in res[part]["wrong"][:3])})
    if not res["correct"]:
        res["steps"] = dev["steps"]
    return res


# ---------------------------------------------------------------- lessons
@app.get("/api/lessons")
def lessons() -> dict[str, Any]:
    done = db.completed_lessons()
    items = [dict(l, completed=l["id"] in done) for l in cur.lesson_list()]
    return {"tracks": {str(k): v for k, v in cur.TRACKS.items()}, "lessons": items}


def _lesson_or_404(lesson_id: str) -> None:
    if lesson_id not in cur.LESSON_INDEX:
        raise HTTPException(404, "lesson not found")


@app.get("/api/lessons/{lesson_id}")
def lesson(lesson_id: str) -> dict[str, Any]:
    _lesson_or_404(lesson_id)
    out = cur.public_lesson(lesson_id)
    out["draft"] = db.get_draft(lesson_id)
    out["completed"] = lesson_id in db.completed_lessons()
    return out


@app.get("/api/lessons/{lesson_id}/solution")
def lesson_solution(lesson_id: str) -> dict[str, str]:
    _lesson_or_404(lesson_id)
    return {"solution": cur.LESSON_INDEX[lesson_id]["solution"]}


class CodeReq(BaseModel):
    code: str = ""


@app.put("/api/lessons/{lesson_id}/draft")
def lesson_draft(lesson_id: str, req: CodeReq) -> dict[str, bool]:
    _lesson_or_404(lesson_id)
    db.save_draft(lesson_id, req.code)
    return {"saved": True}


@app.post("/api/lessons/{lesson_id}/check")
def lesson_check(lesson_id: str, req: CodeReq) -> dict[str, Any]:
    _lesson_or_404(lesson_id)
    db.save_draft(lesson_id, req.code)
    res = cur.check_code(lesson_id, req.code)
    track = cur.LESSON_INDEX[lesson_id]["track"]
    chip = {6: "8255", 7: "8253", 8: "8259"}.get(track, "asm")
    db.record_attempt("lesson", chip, lesson_id, res["passed"],
                      {"message": "; ".join(i["message"] for i in res["items"] if not i["ok"])[:500]})
    if res["passed"]:
        db.mark_complete(lesson_id)
    return res


@app.post("/api/lessons/{lesson_id}/export")
def lesson_export(lesson_id: str, req: CodeReq) -> dict[str, str]:
    _lesson_or_404(lesson_id)
    path = cur.export_lesson(lesson_id, req.code, export_dir())
    return {"path": str(path), "filename": path.name}


# ---------------------------------------------------------------- boss challenges
@app.get("/api/boss")
def boss_list() -> dict[str, Any]:
    return {"challenges": boss.challenge_list(), "progress": db.boss_progress()}


def _boss_or_404(cid: str) -> None:
    if cid not in boss.CHALLENGE_INDEX:
        raise HTTPException(404, "challenge not found")


@app.get("/api/boss/{cid}")
def boss_get(cid: str) -> dict[str, Any]:
    _boss_or_404(cid)
    out = boss.public_challenge(cid)
    out["progress"] = db.boss_progress().get(cid, [])
    return out


class BossGradeReq(BaseModel):
    stage: int
    answers: dict[str, Any] = Field(default_factory=dict)


@app.post("/api/boss/{cid}/grade")
def boss_grade(cid: str, req: BossGradeReq) -> dict[str, Any]:
    _boss_or_404(cid)
    try:
        res = boss.grade_stage(cid, req.stage, req.answers)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    chip = "decoding" if req.stage == 1 else ("asm" if req.stage == 3 else "boss")
    db.record_attempt("boss", chip, f"{cid}-stage{req.stage}", res["correct"],
                      {"title": boss.CHALLENGE_INDEX[cid]["title"], "stage": req.stage})
    if res["correct"]:
        db.mark_boss_stage(cid, req.stage)
        if req.stage == 1:
            res["locked"] = res["solution"]
        if req.stage == 2:
            res["locked"] = res["solution"]
    return res


@app.get("/api/boss/{cid}/solution")
def boss_solution(cid: str) -> dict[str, Any]:
    _boss_or_404(cid)
    return boss.solution(cid)


# ---------------------------------------------------------------- dashboard
@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
    done = db.completed_lessons()
    tracks = []
    for t, title in cur.TRACKS.items():
        ids = [l["id"] for l in cur.LESSONS if l["track"] == t]
        tracks.append({"track": t, "title": title, "total": len(ids), "done": sum(1 for i in ids if i in done)})
    by_chip = db.accuracy_by("chip")
    chips = {k: by_chip.get(k, {"attempts": 0, "correct": 0, "accuracy": None})
             for k in ("8255", "8253", "8259", "decoding")}
    bp = db.boss_progress()
    return {"tracks": tracks, "chips": chips, "topics": db.accuracy_by("topic"), "weak_spots": db.weak_spots(),
            "recent_mistakes": db.recent_mistakes(8), "totals": db.totals(),
            "lessons_done": len(done), "lessons_total": len(cur.LESSONS),
            "boss_done": sum(1 for v in bp.values() if 3 in v), "boss_total": len(boss.CHALLENGES)}


@app.get("/api/weakspots/next")
def weakspot_next() -> dict[str, Any]:
    spots = db.weak_spots(limit=3)
    if spots:
        target = random.choice(spots[:3]) if len(spots) > 1 and random.random() < 0.3 else spots[0]
        topic = target["topic"]
        reason = f"Weak spot: {target['label']} ({target['accuracy']}% over {target['attempts']} attempts)"
    else:
        stats = db.accuracy_by("topic")
        candidates = list(cw.WORDS) + ["decoder_beginner", "decoder_intermediate", "decoder_exam"]
        topic = min(candidates, key=lambda k: (stats.get(k, {}).get("attempts", 0), random.random()))
        reason = "No weak spots yet - practising your least-drilled topic: " + db.TOPIC_LABELS.get(topic, topic)
    if topic.startswith("decoder_"):
        diff = topic.split("_", 1)[1]
        return {"type": "decoder", "reason": reason, "topic": topic,
                "problem": _public_problem(_problem(diff, None, None, None, None))}
    return {"type": "drill", "reason": reason, "topic": topic, "drill": cw.make_drill(kind=topic)}


@app.post("/api/progress/reset")
def progress_reset() -> dict[str, bool]:
    db.reset_all()
    return {"reset": True}
