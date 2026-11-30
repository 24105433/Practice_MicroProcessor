"""Unit tests for the 8086 CPU Emulator and all 24 Hands-On Guided Labs."""

import pytest

from backend.sim.cpu_emu import CPU8086
from backend.sim.lessons import LABS, run_and_verify_lab


def test_cpu_emu_real_interfacing_program_all_three_chips():
    code = """
    ; Configure 8255A (0300h +2), 8253 (0310h +2), and 8259A (0020h +2)
    PORTA EQU 0300h
    PPI_CTRL EQU 0306h

    MOV DX, PPI_CTRL
    MOV AL, 80h
    OUT DX, AL
    MOV DX, PORTA
    MOV AL, 5Ah
    OUT DX, AL

    ; BSR Set PC3 (0000_011_1b = 07h)
    MOV DX, PPI_CTRL
    MOV AL, 07h
    OUT DX, AL

    ; 8253 Counter 0: Mode 3 Square Wave, N=2000 (07D0h)
    MOV DX, 0316h
    MOV AL, 36h
    OUT DX, AL
    MOV DX, 0310h
    MOV AL, 0D0h
    OUT DX, AL
    MOV AL, 07h
    OUT DX, AL

    ; 8259A Single 8086 base 40h, unmask IR0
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
    cpu = CPU8086()
    cpu.load_program(code)
    state = cpu.run()

    assert state["stopped_reason"] == "COMPLETED"
    assert cpu.bus.ppi.port_a_out == 0x5A
    assert cpu.bus.ppi.port_c_out == 0x08
    assert cpu.bus.pit.counters[0].effective_count == 2000
    assert cpu.bus.pit.counters[0].output_freq_hz == 500.0
    assert cpu.bus.pic.init_state == "READY"
    assert cpu.bus.pic.vector_base == 0x40

    # Trigger IR0 and then execute EOI via assembly
    trig = cpu.bus.pic.trigger_ir(0, cpu_if=bool(cpu.flags["IF"]))
    assert trig["accepted"] and cpu.bus.pic.isr == 0x01

    cpu.load_program("MOV AL, 20h\nOUT 20h, AL\nHLT", reset_hardware=False)
    cpu.run()
    assert cpu.bus.pic.isr == 0x00


def test_cpu_loop_guard_prevents_infinite_hang():
    cpu = CPU8086()
    cpu.load_program("SPIN:\n  INC AX\n  JMP SPIN")
    state = cpu.run(max_steps=100)
    assert state["stopped_reason"] == "STEP_LIMIT"
    assert state["run_steps"] == 100
    assert cpu.get_reg("AX") == 50


def test_cpu_alu_mul_div_shifts_stack():
    code = """
    MOV AL, 12
    MOV BL, 10
    MUL BL          ; AX = 120
    MOV CL, 7
    DIV CL          ; AL = 17, AH = 1
    PUSH AX
    MOV AX, 0
    POP BX          ; BX = 0111h (AH=1, AL=17)
    MOV DL, 81h
    ROL DL, 1       ; DL = 03h, CF = 1
    HLT
    """
    cpu = CPU8086()
    cpu.load_program(code)
    cpu.run()
    assert cpu.get_reg("BL") == 17
    assert cpu.get_reg("BH") == 1
    assert cpu.get_reg("DL") == 0x03
    assert cpu.flags["CF"] == 1


def test_exact_24_labs_present():
    assert len(LABS) == 24
    assert [lab.number for lab in LABS] == list(range(1, 25))


@pytest.mark.parametrize("lab", LABS, ids=[lab.id for lab in LABS])
def test_every_lab_reference_solution_passes(lab):
    res = run_and_verify_lab(lab.id, lab.solution_code)
    assert res.error is None, f"Lab {lab.id} error: {res.error}"
    assert res.passed is True, f"Lab {lab.id} failed checks: {res.checks}"
