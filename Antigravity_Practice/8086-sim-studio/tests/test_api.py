"""FastAPI TestClient integration tests covering all UI assets and REST API endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    app = create_app(db_path=tmp_path / "test_progress.db", exports_dir=tmp_path / "exports")
    app.state._test_exports_dir = tmp_path / "exports"
    with TestClient(app) as c:
        yield c


def test_frontend_html_and_static_assets_serve_cleanly(client: TestClient):
    r_idx = client.get("/")
    assert r_idx.status_code == 200
    assert "8086 Live Hardware" in r_idx.text

    for asset in ("/static/styles.css", "/static/svg_diagrams.js", "/static/app.js"):
        r = client.get(asset)
        assert r.status_code == 200
        assert len(r.text) > 500


def test_health_and_live_simulator_endpoints(client: TestClient):
    assert client.get("/api/health").json() == {"status": "ok", "labs_count": 24}

    st = client.get("/api/sim/state").json()
    assert "cpu" in st and "hardware" in st
    assert len(st["presets"]) >= 3

    # Run a full 8255 + 8253 + 8259 program
    code = """
    MOV DX, 0306h
    MOV AL, 80h
    OUT DX, AL
    MOV DX, 0300h
    MOV AL, 0A5h
    OUT DX, AL
    MOV AL, 13h
    OUT 20h, AL
    MOV AL, 40h
    OUT 22h, AL
    MOV AL, 01h
    OUT 22h, AL
    MOV AL, 0FEh
    OUT 22h, AL
    STI
    HLT
    """
    r_run = client.post("/api/sim/run", json={"code": code})
    assert r_run.status_code == 200
    body = r_run.json()
    assert body["hardware"]["ppi"]["port_a"]["value"] == 0xA5
    assert body["hardware"]["pic"]["ready"] is True

    # Trigger IR0 -> accepted, ISR bit 0 set
    r_trig = client.post("/api/sim/pic/trigger", json={"ir": 0})
    assert r_trig.status_code == 200
    assert r_trig.json()["trigger_result"]["accepted"] is True
    assert r_trig.json()["hardware"]["pic"]["isr"]["value"] == 0x01

    # Send EOI -> ISR cleared
    r_eoi = client.post("/api/sim/pic/eoi", json={"word": 0x20})
    assert r_eoi.status_code == 200
    assert r_eoi.json()["hardware"]["pic"]["isr"]["value"] == 0x00

    # Toggle PPI input switch
    r_in = client.post("/api/sim/ppi/input", json={"port": "A", "bit": 3, "high": True})
    assert r_in.status_code == 200
    assert r_in.json()["hardware"]["ppi"]["port_a"]["in"] == 0x08

    # Step execution
    client.post("/api/sim/load", json={"code": "MOV AX, 1234h\nINC AX\nHLT"})
    s1 = client.post("/api/sim/step", json={}).json()
    assert s1["cpu"]["regs"]["AX"] == 0x1234
    s2 = client.post("/api/sim/step", json={}).json()
    assert s2["cpu"]["regs"]["AX"] == 0x1235


def test_decoder_and_cmdbyte_endpoints(client: TestClient):
    presets = client.get("/api/decoder/presets").json()["presets"]
    assert len(presets) >= 4
    c0 = presets[0]
    ev = client.post(
        "/api/decoder/evaluate",
        json={"circuit": c0, "address": c0["base_address"], "bhe_n": 1, "mio_n": 0},
    ).json()["evaluation"]
    assert ev["cs_active"] is True

    # Quiz flow
    qz = client.post("/api/decoder/quiz/new", json={"bus_mode": "even", "topology": "74ls138"}).json()["puzzle"]
    g = client.post(
        "/api/decoder/quiz/grade",
        json={
            "puzzle_id": qz["id"],
            "bits": qz["base_pattern"],
            "ports": [p["hex"] for p in qz["ports"]],
        },
    ).json()["result"]
    assert g["passed"] is True

    # Command byte endpoints
    assert client.post("/api/cmdbyte/decode/8255", json={"byte": 0x80}).json()["kind"] == "MODE_SET"
    assert client.post("/api/cmdbyte/decode/8253", json={"byte": 0x36, "clock_hz": 1_000_000, "reload_raw": 1000}).json()["timing"]["output_freq_hz"] == 1000.0
    assert client.post("/api/cmdbyte/calc/8253", json={"clock_hz": 1_000_000, "target_delay_ms": 5.0, "bcd": True}).json()["reload_hex"] == "5000h"
    assert len(client.post("/api/cmdbyte/decode/8259", json={"icw1": 0x13, "icw2": 0x40, "icw4": 0x01}).json()["ivt"]) == 8

    # Drill flow (submit wrong answer to verify weak-bit logging)
    dr = client.post("/api/cmdbyte/drill/new", json={"chip": "8255", "direction": "encode"}).json()["drill"]
    gr = client.post("/api/cmdbyte/drill/grade", json={"drill_id": dr["id"], "answer": "ZZ"}).json()["result"]
    assert gr["correct"] is False


def test_labs_verify_export_and_progress_dashboard(client: TestClient):
    labs = client.get("/api/labs").json()["labs"]
    assert len(labs) == 24

    lab5 = client.get("/api/labs/u2_01_ppi_mode0_leds").json()["lab"]
    ver = client.post("/api/labs/u2_01_ppi_mode0_leds/verify", json={"code": lab5["solution_code"]}).json()
    assert ver["passed"] is True

    exp = client.post("/api/labs/u2_01_ppi_mode0_leds/export", json={"code": lab5["solution_code"]}).json()
    assert exp["exported"] is True
    exp_path = Path(exp["path"])
    assert exp_path.exists()
    assert "ORG 100h" in exp_path.read_text(encoding="utf-8")

    prog = client.get("/api/progress").json()
    assert prog["summary"]["labs_completed"] == 1

    targ = client.post("/api/progress/targeted-drill", json={}).json()
    assert targ["kind"] in ("decoder", "cmdbyte")
