"""Assembly course, interpreter and boss challenges."""
import pytest

from app.engine import asm_curriculum as cur
from app.engine import asm_sim
from app.engine import boss_challenges as boss


def test_thirty_lessons_in_eight_tracks():
    assert len(cur.LESSONS) == 30
    counts = {t: sum(1 for l in cur.LESSONS if l["track"] == t) for t in cur.TRACKS}
    assert counts == {1: 4, 2: 3, 3: 4, 4: 4, 5: 3, 6: 4, 7: 4, 8: 4}
    assert len({l["id"] for l in cur.LESSONS}) == 30


@pytest.mark.parametrize("lesson", cur.LESSONS, ids=lambda l: l["id"])
def test_solution_passes_and_starter_fails(lesson):
    for key in ("concept", "task", "starter", "hints", "solution"):
        assert lesson[key]
    sol = cur.check_code(lesson["id"], lesson["solution"])
    assert sol["passed"], [i for i in sol["items"] if not i["ok"]]
    assert not cur.check_code(lesson["id"], lesson["starter"])["passed"]


def test_msb_before_lsb_is_caught():
    code = "MOV AL,36h\nOUT 43h,AL\nMOV AL,07h\nOUT 40h,AL\nMOV AL,0D0h\nOUT 40h,AL\nRET"
    r = cur.check_code("t7-1", code)
    assert not r["passed"]
    assert any("ORDER" in i["message"] for i in r["items"])


def test_port_above_ff_requires_dx():
    r = cur.check_code("t6-4", "MOV AL,80h\nOUT 0F06h,AL\nRET")
    assert not r["passed"]
    assert any("DX" in i["message"] for i in r["items"] if not i["ok"])


def test_isr_must_use_iret():
    sol = cur.LESSON_INDEX["t8-2"]["solution"].replace("    IRET", "    RET")
    r = cur.check_code("t8-2", sol)
    assert not r["passed"] and any("IRET" in i["message"] for i in r["items"] if not i["ok"])


def test_isr_missing_eoi_is_caught():
    sol = cur.LESSON_INDEX["t8-3"]["solution"].replace("    OUT PIC_CMD, AL\n    POP AX", "    POP AX")
    r = cur.check_code("t8-3", sol)
    assert not r["passed"] and any("EOI" in i["message"] for i in r["items"] if not i["ok"])


def test_unbalanced_push_in_isr_is_caught():
    sol = cur.LESSON_INDEX["t8-3"]["solution"].replace("    POP AX\n", "")
    r = cur.check_code("t8-3", sol)
    assert not r["passed"]


def test_shift_count_must_be_cl():
    code = "MOV AL,3\nMOV BL,80h\nMOV DL,81h\nSHL AL,4\nMOV CL,7\nSHR BL,CL\nROL DL,1\nRET"
    assert not cur.check_code("t3-4", code)["passed"]


def test_sim_basics():
    r = asm_sim.run("MOV AX, 0FFFFh\nADD AX, 1\nRET")
    assert r.regs["AX"] == 0 and r.flags["CF"] == 1 and r.flags["ZF"] == 1
    r = asm_sim.run("MOV CX, 3\nXOR AX, AX\nl: ADD AX, 2\nLOOP l\nRET")
    assert r.regs["AX"] == 6
    r = asm_sim.run("MOV AX, 1000\nMOV DX, 0\nMOV BX, 7\nDIV BX\nRET")
    assert (r.regs["AX"], r.regs["DX"]) == (142, 6)


def test_sim_rejects_mem_to_mem():
    r = asm_sim.run("MOV a, b\nRET\na DW 1\nb DW 2")
    assert r.error and "memory to memory" in r.error


def test_export(tmp_path):
    p = cur.export_lesson("t6-2", "MOV AL, 80h\r\nOUT 83h, AL\r\n", tmp_path)
    assert p.name == "t6-2.asm"
    text = p.read_text()
    assert "OUT 83h, AL" in text and "\r\n" not in text


def test_eight_boss_challenges():
    assert len(boss.CHALLENGES) == 8


@pytest.mark.parametrize("c", boss.CHALLENGES, ids=lambda c: c["id"])
def test_boss_solutions_pass_all_stages(c):
    sol = boss.solution(c["id"])
    assert boss.grade_stage(c["id"], 1, sol["addresses"])["correct"]
    assert boss.grade_stage(c["id"], 2, sol["words"])["correct"]
    r3 = boss.grade_stage(c["id"], 3, {"code": sol["code"]})
    assert r3["correct"], [i for i in r3["items"] if not i["ok"]]
    assert not boss.grade_stage(c["id"], 3, {"code": c["code"]["starter"]})["correct"]


def test_boss_stage2_bit_diff():
    r = boss.grade_stage("b2", 2, {"pit_cw": "36h", "lsb": "D0h", "msb": "07h"})
    assert not r["correct"]
    assert r["wrong"][0]["diff"]["wrong_bits"] == [7]  # Counter 0 instead of Counter 2


def test_boss_b8_even_odd_pair():
    sol = boss.solution("b8")["addresses"]
    assert sol["0:0"] == "C018h" and sol["1:0"] == "C019h"
