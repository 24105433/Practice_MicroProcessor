"""FastAPI endpoint tests (TestClient / httpx) against a temporary database."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDY_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("EXPORT_DIR", str(tmp_path / "exports"))
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_index_and_static(client):
    r = client.get("/")
    assert r.status_code == 200 and "8086" in r.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/api/health").json() == {"status": "ok"}


def test_words_encode_decode(client):
    assert len(client.get("/api/words").json()) == 10
    r = client.post("/api/words/encode", json={"kind": "8255_mode", "fields": {
        "ga_mode": 0, "port_a": 1, "pc_upper": 1, "gb_mode": 0, "port_b": 1, "pc_lower": 1}})
    assert r.json()["hex"] == "9Bh"
    r = client.post("/api/words/decode", json={"kind": "8253_cw", "value": "B6h"})
    assert r.json()["fields"] == {"sc": 2, "rl": 3, "mode": 3, "bcd": 0}
    assert client.post("/api/words/decode", json={"kind": "8253_cw", "value": "F6h"}).status_code == 400


def test_pit_and_pic_tools(client):
    r = client.post("/api/pit/count", json={"f_clk": 2_000_000, "f_out": 1000}).json()
    assert (r["lsb"], r["msb"]) == (0xD0, 0x07)
    r = client.post("/api/pic/sequence", json={"single": True, "base_type": 64, "enabled_irs": [2]}).json()
    assert [s["hex"] for s in r["sequence"]] == ["13h", "40h", "01h", "FBh"]
    assert r["ivt"][2]["address"] == 0x108
    assert client.get("/api/pic/ivt", params={"base": "40h", "ir": 2}).json()["address_hex"] == "0108h"


def test_drill_flow_records_attempts(client):
    d = client.get("/api/drill", params={"kind": "8253_cw", "mode": "encode"}).json()
    ok = client.post("/api/drill/grade", json={"kind": d["kind"], "mode": "encode", "value": d["value"],
                                               "answer": d["hex"]}).json()
    assert ok["correct"]
    bad = client.post("/api/drill/grade", json={"kind": d["kind"], "mode": "encode", "value": d["value"],
                                                "answer": f"{d['value'] ^ 1:02X}"}).json()
    assert not bad["correct"] and bad["diff"]["wrong_bits"] == [0]
    dash = client.get("/api/dashboard").json()
    assert dash["chips"]["8253"]["attempts"] == 2
    assert dash["recent_mistakes"][0]["topic"] == "8253_cw"


def test_decoder_flow(client):
    p = client.get("/api/decoder/problem", params={"difficulty": "exam", "seed": 5}).json()
    assert "table" not in p["devices"][0]  # answers are not sent with the problem
    params = p["params"]
    sol = client.post("/api/decoder/solution", json=params).json()["devices"][0]
    bits = [e["kind"] for e in sol["table"]]
    answers = {r["id"]: r["hex"] for r in sol["registers"]}
    r = client.post("/api/decoder/grade", json={"params": params, "bits": bits, "addresses": answers}).json()
    assert r["correct"]
    bits[0] = "1" if bits[0] != "1" else "0"
    r = client.post("/api/decoder/grade", json={"params": params, "bits": bits, "addresses": answers}).json()
    assert not r["correct"] and r["bits"]["wrong"][0]["line"] == "A15" and r["steps"]


def test_lessons_flow(client):
    data = client.get("/api/lessons").json()
    assert len(data["lessons"]) == 30 and len(data["tracks"]) == 8
    l = client.get("/api/lessons/t6-2").json()
    assert "solution" not in l and l["starter"]
    r = client.post("/api/lessons/t6-2/check", json={"code": l["starter"]}).json()
    assert not r["passed"]
    assert client.get("/api/lessons/t6-2").json()["draft"] == l["starter"]
    sol = client.get("/api/lessons/t6-2/solution").json()["solution"]
    assert client.post("/api/lessons/t6-2/check", json={"code": sol}).json()["passed"]
    assert next(x for x in client.get("/api/lessons").json()["lessons"] if x["id"] == "t6-2")["completed"]
    client.put("/api/lessons/t1-1/draft", json={"code": "MOV AX, 1"})
    assert client.get("/api/lessons/t1-1").json()["draft"] == "MOV AX, 1"
    assert client.get("/api/lessons/nope").status_code == 404


def test_export_writes_file(client, tmp_path):
    r = client.post("/api/lessons/t7-1/export", json={"code": "MOV AL, 36h\nOUT 43h, AL\n"}).json()
    assert r["filename"] == "t7-1.asm"
    assert (tmp_path / "exports" / "t7-1.asm").read_text().count("OUT 43h") == 1


def test_boss_flow(client):
    lst = client.get("/api/boss").json()
    assert len(lst["challenges"]) == 8
    c = client.get("/api/boss/b4").json()
    assert len(c["devices"]) == 3 and "solution" not in c
    sol = client.get("/api/boss/b4/solution").json()
    r1 = client.post("/api/boss/b4/grade", json={"stage": 1, "answers": sol["addresses"]}).json()
    assert r1["correct"] and r1["locked"]
    r2 = client.post("/api/boss/b4/grade", json={"stage": 2, "answers": sol["words"]}).json()
    assert r2["correct"]
    r3 = client.post("/api/boss/b4/grade", json={"stage": 3, "answers": {"code": sol["code"]}}).json()
    assert r3["correct"]
    assert client.get("/api/boss").json()["progress"]["b4"] == [1, 2, 3]
    assert client.post("/api/boss/b4/grade", json={"stage": 9, "answers": {}}).status_code == 400


def test_weak_spot_mode(client):
    first = client.get("/api/weakspots/next").json()
    assert first["type"] in ("drill", "decoder")
    for _ in range(3):
        client.post("/api/drill/grade", json={"kind": "8259_icw4", "mode": "encode", "value": 1, "answer": "00"})
    nxt = client.get("/api/weakspots/next").json()
    assert nxt["type"] == "drill" and nxt["topic"] == "8259_icw4"
    assert client.get("/api/dashboard").json()["weak_spots"][0]["topic"] == "8259_icw4"


def test_reset(client):
    client.post("/api/drill/grade", json={"kind": "8255_bsr", "mode": "encode", "value": 9, "answer": "09"})
    client.post("/api/progress/reset")
    assert client.get("/api/dashboard").json()["totals"]["attempts"] == 0
