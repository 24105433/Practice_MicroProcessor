"""Canonical textbook values for the 8255, 8253 and 8259 (see .claude/skills/x86-interfacing-spec)."""
import pytest

from app.engine import control_words as cw


# ------------------------------------------------------------------ 8255
@pytest.mark.parametrize("kwargs,expected", [
    ({}, 0x80),  # all outputs, mode 0
    (dict(port_a_in=True, pc_upper_in=True, port_b_in=True, pc_lower_in=True), 0x9B),  # all inputs
    (dict(port_a_in=True), 0x90),
    (dict(port_b_in=True), 0x82),
    (dict(pc_upper_in=True, pc_lower_in=True), 0x89),
    (dict(ga_mode=1, gb_mode=1), 0xA4),
    (dict(ga_mode=2), 0xC0),
])
def test_8255_mode_set(kwargs, expected):
    assert cw.ppi_mode_word(**kwargs) == expected


def test_8255_decode_9b():
    d = cw.decode("8255_mode", 0x9B)
    assert d == {"ga_mode": 0, "port_a": 1, "pc_upper": 1, "gb_mode": 0, "port_b": 1, "pc_lower": 1}


def test_8255_mode2_alias_1x():
    # D6-D5 = 11 is also mode 2
    assert cw.decode("8255_mode", 0xE0)["ga_mode"] == 2


@pytest.mark.parametrize("bit,set_,expected", [(4, True, 0x09), (4, False, 0x08), (7, True, 0x0F),
                                               (0, False, 0x00), (0, True, 0x01), (7, False, 0x0E)])
def test_8255_bsr(bit, set_, expected):
    assert cw.ppi_bsr_word(bit, set_) == expected


def test_8255_dispatch_on_d7():
    assert cw.decode_8255(0x09)["kind"] == "8255_bsr"
    assert cw.decode_8255(0x09)["fields"] == {"bit": 4, "action": 1}
    assert cw.decode_8255(0x80)["kind"] == "8255_mode"


def test_8255_bsr_rejects_nonzero_dont_care():
    with pytest.raises(cw.ControlWordError):
        cw.decode("8255_bsr", 0x19)


# ------------------------------------------------------------------ 8253
@pytest.mark.parametrize("args,expected", [
    ((0, 3, 2, False), 0x34),
    ((0, 3, 3, False), 0x36),
    ((1, 3, 3, False), 0x76),
    ((2, 3, 3, False), 0xB6),
    ((0, 3, 0, False), 0x30),
    ((1, 1, 2, False), 0x54),
    ((2, 3, 3, True), 0xB7),
    ((1, 3, 0, False), 0x70),
])
def test_8253_control_word(args, expected):
    assert cw.pit_control_word(*args) == expected


def test_8253_sc11_invalid():
    with pytest.raises(cw.ControlWordError):
        cw.pit_control_word(3, 3, 0)
    with pytest.raises(cw.ControlWordError):
        cw.decode("8253_cw", 0xF6)


def test_8253_mode_x10_x11_aliases():
    assert cw.decode("8253_cw", 0x3C)["mode"] == 2  # M = 110
    assert cw.decode("8253_cw", 0x3E)["mode"] == 3  # M = 111


def test_8253_count_16bit():
    r = cw.pit_count(2_000_000, f_out=1000)
    assert r["n"] == 2000 and r["lsb"] == 0xD0 and r["msb"] == 0x07
    assert not r["eight_bit"] and r["rl"] == 3


def test_8253_count_8bit():
    r = cw.pit_count(100_000, f_out=1000)
    assert r["n"] == 100 and r["eight_bit"] and r["rl"] == 1 and r["lsb"] == 0x64


def test_8253_count_255_boundary():
    assert cw.pit_count(255, f_out=1)["eight_bit"]
    assert not cw.pit_count(256, f_out=1)["eight_bit"]


def test_8253_count_delay():
    r = cw.pit_count(1_000_000, delay_s=0.01)
    assert r["n"] == 10000 and r["load"] == 0x2710


def test_8253_max_count_loads_zero():
    r = cw.pit_count(65536, f_out=1)
    assert r["fits"] and r["load"] == 0 and r["lsb"] == 0 and r["msb"] == 0
    r = cw.pit_count(10000, f_out=1, bcd=True)
    assert r["fits"] and r["load"] == 0


def test_8253_bcd_load():
    r = cw.pit_count(5000, f_out=1, bcd=True)
    assert r["load"] == 0x5000 and r["lsb"] == 0x00 and r["msb"] == 0x50


def test_8253_too_big_needs_cascade():
    r = cw.pit_count(2_000_000, f_out=1)
    assert not r["fits"]
    a, b = r["cascade"]
    assert a * b == 2_000_000 and a <= 65536 and b <= 65536


# ------------------------------------------------------------------ 8259
def test_8259_icw1():
    assert cw.pic_icw1(level=False, single=True) == 0x13
    assert cw.pic_icw1(level=False, single=False) == 0x11
    assert cw.pic_icw1(level=True, single=True) == 0x1B


def test_8259_icw2():
    assert cw.pic_icw2(0x20) == 0x20
    assert cw.pic_icw2(0x40) == 0x40
    assert cw.pic_icw2(0x80) == 0x80
    with pytest.raises(cw.ControlWordError):
        cw.pic_icw2(0x21)


def test_8259_icw3():
    assert cw.pic_icw3_master([2]) == 0x04
    assert cw.pic_icw3_master([3]) == 0x08
    assert cw.pic_icw3_slave(2) == 0x02


def test_8259_icw4():
    assert cw.pic_icw4() == 0x01
    assert cw.pic_icw4(aeoi=True) == 0x03
    assert cw.pic_icw4(sfnm=True, buf=3) == 0x1D
    assert cw.pic_icw4(buf=2) == 0x09


def test_8259_ocw1():
    assert cw.pic_ocw1([0]) == 0xFE
    assert cw.pic_ocw1([2]) == 0xFB
    assert cw.pic_ocw1(list(range(8))) == 0x00
    assert cw.pic_ocw1([]) == 0xFF


def test_8259_eoi():
    assert cw.pic_eoi() == 0x20
    assert cw.pic_eoi(3) == 0x63
    assert cw.encode("8259_ocw2", {"cmd": 1, "level": 0}) == 0x20


def test_8259_a0_0_identification():
    assert cw.identify_pic_a0_0(0x13) == "ICW1"
    assert cw.identify_pic_a0_0(0x20) == "OCW2"
    assert cw.identify_pic_a0_0(0x0B) == "OCW3"


def test_8259_ivt():
    r = cw.pic_ivt(0x40, 2)
    assert r["type"] == 0x42 and r["address"] == 0x108
    assert r["cs_at"] == "0000:010Ah"
    assert cw.pic_ivt(0x08, 0)["address"] == 0x20
    assert cw.pic_ivt(0x80, 5)["address"] == 0x214
    assert cw.pic_ivt(0x70, 0)["address"] == 0x1C0


def test_8259_sequence_single_skips_icw3():
    seq = cw.pic_sequence(single=True, base_type=0x08, enabled_irs=[0])
    assert [s["name"] for s in seq] == ["ICW1", "ICW2", "ICW4", "OCW1 (IMR)"]
    assert [s["value"] for s in seq] == [0x13, 0x08, 0x01, 0xFE]
    assert [s["a0"] for s in seq] == [0, 1, 1, 1]


def test_8259_sequence_cascade_master_and_slave():
    m = cw.pic_sequence(single=False, base_type=0x08, slave_irs=[2])
    assert [s["value"] for s in m] == [0x11, 0x08, 0x04, 0x01]
    s = cw.pic_sequence(single=False, base_type=0x70, slave_id=2)
    assert [x["value"] for x in s] == [0x11, 0x70, 0x02, 0x01]


# ------------------------------------------------------------------ explanations & drills
def test_explain_is_msb_first_and_complete():
    rows = cw.explain("8253_cw", 0x36)
    assert rows[0]["bits"] == "D7-D6"
    assert sum(len(r["raw"]) for r in rows) == 8


def test_bit_diff_points_at_wrong_bits():
    d = cw.bit_diff("8253_cw", 0x36, 0x34)
    assert d["wrong_bits"] == [1]
    assert d["fields"][0]["bits"] == "D3-D1"


@pytest.mark.parametrize("kind", list(cw.WORDS))
def test_encode_decode_roundtrip(kind):
    for seed in range(25):
        d = cw.make_drill(kind=kind, seed=seed)
        assert cw.encode(kind, cw.decode(kind, d["value"])) == d["value"]


def test_drill_grading_encode():
    d = cw.make_drill(kind="8255_mode", mode="encode", seed=1)
    ok = cw.grade_drill("8255_mode", "encode", d["value"], d["hex"])
    assert ok["correct"]
    bad = cw.grade_drill("8255_mode", "encode", d["value"], f"{d['value'] ^ 0x10:02X}h")
    assert not bad["correct"] and bad["diff"]["wrong_bits"] == [4]


def test_drill_grading_encode_accepts_alias():
    # 8253 mode 2 encoded as M=110 is the same word
    assert cw.grade_drill("8253_cw", "encode", 0x34, "3Ch")["correct"]


def test_drill_grading_decode():
    d = cw.make_drill(kind="8259_icw1", mode="decode", seed=3)
    truth = cw.decode("8259_icw1", d["value"])
    assert cw.grade_drill("8259_icw1", "decode", d["value"], truth)["correct"]
    wrong = dict(truth, sngl=1 - truth["sngl"])
    r = cw.grade_drill("8259_icw1", "decode", d["value"], wrong)
    assert not r["correct"] and r["wrong"][0]["key"] == "sngl"


def test_drill_never_generates_invalid_words():
    for seed in range(200):
        d = cw.make_drill(seed=seed)
        cw.decode(d["kind"], d["value"])  # must not raise
        if d["kind"] == "8259_icw1":
            assert d["value"] & 1  # 8086 needs ICW4


def test_parse_hex_formats():
    assert cw.parse_hex("9Bh") == 0x9B
    assert cw.parse_hex("0B6H") == 0xB6
    assert cw.parse_hex("0x34") == 0x34
    assert cw.parse_hex("10011011b") == 0x9B
