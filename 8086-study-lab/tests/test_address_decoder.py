"""8086 I/O address decoding: banks, 74LS138, gates, don't-care aliases, grading."""
import pytest

from app.engine import address_decoder as ad


def addrs(problem, dev=0):
    return [r["address"] for r in problem["devices"][dev]["registers"]]


def test_rs_lines():
    assert ad.rs_lines("8255", "8bit") == [0, 1]
    assert ad.rs_lines("8255", "even") == [1, 2]
    assert ad.rs_lines("8255", "odd") == [1, 2]
    assert ad.rs_lines("8259", "8bit") == [0]
    assert ad.rs_lines("8259", "even") == [1]


def test_8bit_bus_steps_plus_one():
    # 8255 at 80h-83h: A7=1, A6..A2 = 0 through a NAND gate
    spec = {"bus": "8bit", "method": "gates", "gate_style": "NAND",
            "fixed": {"A7": 1, "A6": 0, "A5": 0, "A4": 0, "A3": 0, "A2": 0}, "devices": [{"chip": "8255"}]}
    p = ad.build_problem(spec)
    assert addrs(p) == [0x80, 0x81, 0x82, 0x83]
    assert p["devices"][0]["step"] == 1


def test_even_bank_steps_plus_two_even():
    spec = {"bus": "even", "method": "gates", "fixed": {"A7": 1, "A6": 0, "A5": 0, "A4": 0, "A3": 0},
            "devices": [{"chip": "8255"}]}
    p = ad.build_problem(spec)
    assert addrs(p) == [0x80, 0x82, 0x84, 0x86]
    assert p["devices"][0]["step"] == 2
    a0 = [t for t in p["devices"][0]["table"] if t["line"] == "A0"][0]
    assert a0["kind"] == "0"


def test_odd_bank_steps_plus_two_odd():
    spec = {"bus": "odd", "method": "gates", "fixed": {"A7": 1, "A6": 0, "A5": 0, "A4": 0, "A3": 0},
            "devices": [{"chip": "8255"}]}
    p = ad.build_problem(spec)
    assert addrs(p) == [0x81, 0x83, 0x85, 0x87]
    gate_inputs = {i["signal"] for i in p["schematic"]["gate"]["inputs"]}
    assert {"BHE#", "A0", "M/IO#"} <= gate_inputs


def test_8259_has_two_registers():
    spec = {"bus": "even", "method": "138", "cba": [4, 3, 2], "fixed": {"A7": 1, "A6": 0, "A5": 0},
            "devices": [{"chip": "8259", "y": 6}]}
    p = ad.build_problem(spec)
    assert addrs(p) == [0x98, 0x9A]


def test_74ls138_output_selects_cba():
    for y in range(8):
        spec = {"bus": "8bit", "method": "138", "cba": [4, 3, 2], "fixed": {"A7": 1, "A6": 0, "A5": 0},
                "devices": [{"chip": "8253", "y": y}]}
        p = ad.build_problem(spec)
        assert addrs(p)[0] == 0x80 | (y << 2)


def test_74ls138_enables():
    spec = {"bus": "8bit", "method": "138", "cba": [4, 3, 2], "fixed": {"A7": 1, "A6": 0, "A5": 0},
            "devices": [{"chip": "8255", "y": 0}]}
    dec = ad.build_problem(spec)["schematic"]["decoder"]
    assert dec["G2A"]["signal"] == "M/IO#"
    assert dec["G1"] == {"kind": "line", "signal": "A7"}  # must be 1
    assert dec["G2B"]["kind"] == "gate" and dec["G2B"]["gate"]["type"] == "OR"  # A6, A5 must be 0


def test_dont_care_aliases():
    spec = {"bus": "8bit", "method": "138", "cba": [4, 3, 2], "fixed": {"A7": 1},
            "devices": [{"chip": "8255", "y": 0}]}
    p = ad.build_problem(spec)
    dev = p["devices"][0]
    # A15-A8, A6, A5 not decoded -> 10 X bits
    assert len(dev["dont_care"]) == 10 and dev["alias_count"] == 1024
    assert dev["registers"][0]["hex"] == "0080h"
    assert dev["registers"][0]["alias_last"] == 0xFFE0


def test_table_has_16_entries_msb_first():
    p = ad.generate_problem("exam", seed=42)
    t = p["devices"][0]["table"]
    assert [e["line"] for e in t] == [f"A{i}" for i in range(15, -1, -1)]
    assert {e["kind"] for e in t} <= {"0", "1", "X", "RS"}


@pytest.mark.parametrize("difficulty", ad.DIFFICULTIES)
def test_random_problems_are_consistent(difficulty):
    for seed in range(60):
        p = ad.generate_problem(difficulty, seed=seed)
        dev = p["devices"][0]
        regs = addrs(p)
        step = 1 if dev["bus"] == "8bit" else 2
        assert all(b - a == step for a, b in zip(regs, regs[1:]))
        if dev["bus"] == "even":
            assert all(a % 2 == 0 for a in regs)
        if dev["bus"] == "odd":
            assert all(a % 2 == 1 for a in regs)
        # every register address must satisfy every fixed bit in the table
        for e in dev["table"]:
            if e["kind"] in "01":
                assert all(((a >> e["index"]) & 1) == int(e["kind"]) for a in regs)
        if difficulty == "beginner":
            assert dev["bus"] == "8bit" and all(a <= 0xFF for a in regs)
        if difficulty == "exam":
            assert dev["bus"] in ("even", "odd") and dev["dont_care"]


def test_generation_is_deterministic():
    a = ad.generate_problem("intermediate", seed=7)
    b = ad.generate_problem("intermediate", seed=7)
    assert addrs(a) == addrs(b)


def test_grade_perfect_and_pinpoints_bits():
    p = ad.generate_problem("exam", chip="8255", bus="odd", method="138", seed=11)
    dev = p["devices"][0]
    bits = [e["kind"] for e in dev["table"]]
    answers = {r["id"]: r["hex"] for r in dev["registers"]}
    assert ad.grade(p, bits, answers)["correct"]

    bad_bits = list(bits)
    bad_bits[15] = "1" if bits[15] != "1" else "0"  # A0
    res = ad.grade(p, bad_bits, None)
    assert not res["correct"] and res["bits"]["wrong"][0]["line"] == "A0"

    first = dev["registers"][0]
    wrong_addr = dict(answers, **{first["id"]: f"{first['address'] ^ 0x4:04X}h"})
    res = ad.grade(p, None, wrong_addr)
    assert not res["correct"]
    assert "A2" in res["addresses"]["wrong"][0]["message"]


def test_multi_device_mixed_banks_share_y_output():
    spec = {"bus": "even", "method": "138", "cba": [5, 4, 3], "fixed": {"A15": 1, "A14": 1, "A13": 0, "A12": 0},
            "devices": [{"chip": "8253", "y": 3, "bus": "even"}, {"chip": "8255", "y": 3, "bus": "odd"}]}
    p = ad.build_problem(spec)
    assert addrs(p, 0) == [0xC018, 0xC01A, 0xC01C, 0xC01E]
    assert addrs(p, 1) == [0xC019, 0xC01B, 0xC01D, 0xC01F]
    odd_cs = p["schematic"]["devices"][1]["cs"]["gate"]["inputs"]
    assert {"signal": "BHE#", "inverted": False} in odd_cs


def test_overlap_rejected():
    with pytest.raises(ad.DecoderError):
        ad.build_problem({"bus": "8bit", "method": "gates", "fixed": {"A0": 1}, "devices": [{"chip": "8255"}]})
