"""
24 Hands-On Executable 8086 Interfacing Labs (Basics -> 8255 -> 8253 -> 8259 -> Boss).

Every lab is verified by actually executing the user's assembly code in `CPU8086`
against stateful virtual 8255A, 8253, and 8259A peripherals!
All starter templates and reference solutions use standard Intel 8086 / emu8086 syntax.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from backend.sim.cpu_emu import AssemblyError, CPU8086
from backend.sim.peripherals import HardwareBus


@dataclass
class LabCheckResult:
    passed: bool
    checks: list[dict[str, Any]]
    state: dict[str, Any]
    error: str | None = None


@dataclass
class LabDef:
    id: str
    number: int
    unit: int
    unit_name: str
    topic: str
    title: str
    difficulty: str
    objective: str
    hardware_brief: str
    bus_config: dict[str, Any]
    initial_inputs: dict[str, int]
    starter_code: str
    solution_code: str
    hints: list[str]
    verifier: Callable[[CPU8086], list[dict[str, Any]]]

    def to_summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "unit": self.unit,
            "unit_name": self.unit_name,
            "topic": self.topic,
            "title": self.title,
            "difficulty": self.difficulty,
        }

    def to_detail(self) -> dict[str, Any]:
        return {
            **self.to_summary(),
            "objective": self.objective,
            "hardware_brief": self.hardware_brief,
            "bus_config": self.bus_config,
            "initial_inputs": self.initial_inputs,
            "starter_code": self.starter_code,
            "solution_code": self.solution_code,
            "hints": self.hints,
        }


DEFAULT_BUS = {
    "ppi_base": 0x0300,
    "ppi_step": 2,
    "pit_base": 0x0310,
    "pit_step": 2,
    "pit_clock_hz": 1_000_000.0,
    "pic_base": 0x0020,
    "pic_step": 2,
}


def _chk(label: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"label": label, "passed": bool(ok), "detail": detail}


# =====================================================================
# UNIT 1: 8086 BASICS (Labs 1–4)
# =====================================================================

def _verify_u1_01(cpu: CPU8086) -> list[dict[str, Any]]:
    return [
        _chk("AX equals 1234h", cpu.get_reg("AX") == 0x1234, f"AX = {cpu.get_reg('AX'):04X}h"),
        _chk("BX equals 5678h", cpu.get_reg("BX") == 0x5678, f"BX = {cpu.get_reg('BX'):04X}h"),
        _chk("CL equals 34h (low byte of AX)", cpu.get_reg("CL") == 0x34, f"CL = {cpu.get_reg('CL'):02X}h"),
        _chk("CH equals 56h (high byte of BX)", cpu.get_reg("CH") == 0x56, f"CH = {cpu.get_reg('CH'):02X}h"),
    ]


def _verify_u1_02(cpu: CPU8086) -> list[dict[str, Any]]:
    return [
        _chk("AL equals 00h after wrap/sub", cpu.get_reg("AL") == 0x00, f"AL = {cpu.get_reg('AL'):02X}h"),
        _chk("Zero Flag (ZF) is 1", cpu.flags["ZF"] == 1, f"ZF = {cpu.flags['ZF']}"),
        _chk("Carry Flag (CF) is 1", cpu.flags["CF"] == 1, f"CF = {cpu.flags['CF']}"),
        _chk("DX equals 0032h (50 decimal)", cpu.get_reg("DX") == 50, f"DX = {cpu.get_reg('DX')}"),
    ]


def _verify_u1_03(cpu: CPU8086) -> list[dict[str, Any]]:
    return [
        _chk("AX equals 0037h (sum 1..10 = 55)", cpu.get_reg("AX") == 55, f"AX = {cpu.get_reg('AX')}"),
        _chk("CX reached 0 via LOOP", cpu.get_reg("CX") == 0, f"CX = {cpu.get_reg('CX')}"),
        _chk("BL has low nibble masked & shifted (0Ah)", cpu.get_reg("BL") == 0x0A, f"BL = {cpu.get_reg('BL'):02X}h"),
    ]


def _verify_u1_04(cpu: CPU8086) -> list[dict[str, Any]]:
    return [
        _chk("AX equals 002Ah (42 = 21 * 2 via CALL)", cpu.get_reg("AX") == 42, f"AX = {cpu.get_reg('AX')}"),
        _chk("BX preserved as 0BEEFh via PUSH/POP", cpu.get_reg("BX") == 0xBEEF, f"BX = {cpu.get_reg('BX'):04X}h"),
        _chk("Stack balanced (SP == FFFEh)", cpu.get_reg("SP") == 0xFFFE, f"SP = {cpu.get_reg('SP'):04X}h"),
    ]


# =====================================================================
# UNIT 2: 8255A PPI INTERFACING (Labs 5–9)
# =====================================================================

def _verify_u2_01(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    return [
        _chk("8255 Control Word = 80h (Mode 0, All Out)", p.control_word == 0x80, f"CW = {p.control_word:02X}h"),
        _chk("Port A direction is OUT", p.dir_a == "OUT", f"PA = {p.dir_a}"),
        _chk("Port A LEDs display AAh (10101010b)", p.port_a_out == 0xAA, f"PA = {p.port_a_out:02X}h"),
    ]


def _verify_u2_02(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    # Input switches on PA set to 0xD5; masked low nibble -> 0x05 written to PB
    return [
        _chk("Port A is IN and Port B is OUT", p.dir_a == "IN" and p.dir_b == "OUT", f"PA={p.dir_a}, PB={p.dir_b}"),
        _chk("Port B outputs masked lower nibble 05h", p.port_b_out == 0x05, f"PB = {p.port_b_out:02X}h (expected 05h from PA=D5h)"),
    ]


def _verify_u2_03(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    bsr_writes = [h for h in p.history if h["op"] == "WRITE" and h["offset"] == 3 and (h["value"] & 0x80) == 0]
    return [
        _chk("Port C configured as Output", p.dir_c_upper == "OUT" and p.dir_c_lower == "OUT", f"PCU={p.dir_c_upper}, PCL={p.dir_c_lower}"),
        _chk("Used BSR control words (D7=0)", len(bsr_writes) >= 3, f"Found {len(bsr_writes)} BSR writes"),
        _chk("Final Port C = 04h (PC2=1, PC5=0)", p.port_c_out == 0x04, f"PC = {p.port_c_out:02X}h ({p.port_c_out:08b}b)"),
    ]


def _verify_u2_04(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    # Initial PA=0x3C -> NOT = 0xC3 written to PB
    return [
        _chk("Port A=IN, Port B=OUT", p.dir_a == "IN" and p.dir_b == "OUT", f"PA={p.dir_a}, PB={p.dir_b}"),
        _chk("Port B equals bitwise NOT of Port A (C3h)", p.port_b_out == 0xC3, f"PB = {p.port_b_out:02X}h (PA switches = 3Ch)"),
    ]


def _verify_u2_05(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    # PCU=IN (initial 0xA0 -> upper nibble A), PCL=OUT -> write 0x0A to PC lower
    return [
        _chk("PC Upper=IN and PC Lower=OUT (CW=88h)", p.dir_c_upper == "IN" and p.dir_c_lower == "OUT", f"CW={p.control_word:02X}h, PCU={p.dir_c_upper}, PCL={p.dir_c_lower}"),
        _chk("PC Lower LEDs mirror PC Upper switches (0Ah)", (p.port_c_out & 0x0F) == 0x0A, f"PCL = {p.port_c_out & 0x0F:02X}h (expected 0Ah from PCU=A0h)"),
    ]


# =====================================================================
# UNIT 3: 8253 PIT TIMING & WAVEFORMS (Labs 10–14)
# =====================================================================

def _verify_u3_01(cpu: CPU8086) -> list[dict[str, Any]]:
    c0 = cpu.bus.pit.counters[0]
    return [
        _chk("Counter 0 configured with 36h (Mode 3, LSB+MSB, Bin)", c0.configured and c0.mode == 3 and c0.rl_mode == 3 and not c0.bcd, f"CW={c0.control_word:02X}h"),
        _chk("Reload count N = 1000 (03E8h)", c0.count_loaded and c0.effective_count == 1000, f"N={c0.effective_count}, raw={c0.raw_reload:04X}h"),
        _chk("Output frequency = 1000 Hz (1 kHz)", c0.output_freq_hz is not None and abs(c0.output_freq_hz - 1000.0) < 0.01, f"f_out={c0.output_freq_hz} Hz"),
    ]


def _verify_u3_02(cpu: CPU8086) -> list[dict[str, Any]]:
    c1 = cpu.bus.pit.counters[1]
    return [
        _chk("Counter 1 configured in Mode 2 (Rate Generator, Bin)", c1.configured and c1.mode == 2 and not c1.bcd, f"CW={c1.control_word:02X}h"),
        _chk("Reload count N = 100 (0064h)", c1.count_loaded and c1.effective_count == 100, f"N={c1.effective_count}"),
        _chk("Output rate = 10,000 Hz (10 kHz)", c1.output_freq_hz is not None and abs(c1.output_freq_hz - 10000.0) < 0.1, f"f_out={c1.output_freq_hz} Hz"),
    ]


def _verify_u3_03(cpu: CPU8086) -> list[dict[str, Any]]:
    c2 = cpu.bus.pit.counters[2]
    return [
        _chk("Counter 2 configured in Mode 3, LSB+MSB, Binary (B6h)", c2.configured and c2.mode == 3 and c2.rl_mode == 3 and not c2.bcd, f"CW={c2.control_word:02X}h"),
        _chk("Loaded 0000h for maximum binary count N = 65536", c2.count_loaded and c2.raw_reload == 0 and c2.effective_count == 65536, f"raw={c2.raw_reload:04X}h, N={c2.effective_count}"),
    ]


def _verify_u3_04(cpu: CPU8086) -> list[dict[str, Any]]:
    c0 = cpu.bus.pit.counters[0]
    return [
        _chk("Counter 0 in Mode 0, LSB+MSB, BCD (31h)", c0.configured and c0.mode == 0 and c0.rl_mode == 3 and c0.bcd, f"CW={c0.control_word:02X}h"),
        _chk("Loaded BCD 5000h -> effective N = 5000 (5.0 ms @ 1 MHz)", c0.count_loaded and c0.bcd_valid and c0.effective_count == 5000, f"raw={c0.raw_reload:04X}h, N={c0.effective_count}, delay={c0.period_ms} ms"),
    ]


def _verify_u3_05(cpu: CPU8086) -> list[dict[str, Any]]:
    c0, c1 = cpu.bus.pit.counters[0], cpu.bus.pit.counters[1]
    prod = c0.effective_count * c1.effective_count if (c0.count_loaded and c1.count_loaded) else 0
    return [
        _chk("Counter 0 Mode 2 loaded (first stage divider)", c0.configured and c0.mode == 2 and c0.count_loaded, f"C0 mode={c0.mode}, N0={c0.effective_count}"),
        _chk("Counter 1 Mode 3 loaded (second stage square wave)", c1.configured and c1.mode == 3 and c1.count_loaded, f"C1 mode={c1.mode}, N1={c1.effective_count}"),
        _chk("Cascaded N0 * N1 = 1,000,000 (1 Hz from 1 MHz)", prod == 1_000_000, f"N0*N1 = {prod:,}"),
    ]


# =====================================================================
# UNIT 4: 8259A PIC INTERRUPT CONTROLLER (Labs 15–19)
# =====================================================================

def _verify_u4_01(cpu: CPU8086) -> list[dict[str, Any]]:
    pic = cpu.bus.pic
    return [
        _chk("8259A reached READY state", pic.init_state == "READY", f"State = {pic.init_state}"),
        _chk("ICW1 = 13h (Edge, Single, ICW4 needed)", pic.icw1 == 0x13, f"ICW1 = {pic.icw1:02X}h" if pic.icw1 is not None else "None"),
        _chk("ICW2 vector base = 40h", pic.vector_base == 0x40, f"Base = {pic.vector_base:02X}h"),
        _chk("ICW4 = 01h (8086 mode, Normal EOI)", pic.icw4 == 0x01 and pic.upm_8086 and not pic.aeoi, f"ICW4 = {pic.icw4:02X}h" if pic.icw4 is not None else "None"),
    ]


def _verify_u4_02(cpu: CPU8086) -> list[dict[str, Any]]:
    pic = cpu.bus.pic
    return [
        _chk("8259A initialized & READY", pic.init_state == "READY", f"State = {pic.init_state}"),
        _chk("IMR = F6h (ONLY IR0 and IR3 unmasked)", pic.imr == 0xF6, f"IMR = {pic.imr:02X}h ({pic.imr:08b}b)"),
        _chk("CPU Interrupt Flag enabled (STI -> IF=1)", cpu.flags["IF"] == 1, f"IF = {cpu.flags['IF']}"),
    ]


def _verify_u4_03(cpu: CPU8086) -> list[dict[str, Any]]:
    pic = cpu.bus.pic
    return [
        _chk("8259A initialized in Cascade mode (SNGL=0)", pic.init_state == "READY" and not pic.sngl, f"State={pic.init_state}, SNGL={pic.sngl}"),
        _chk("ICW2 vector base = 20h", pic.vector_base == 0x20, f"Base = {pic.vector_base:02X}h"),
        _chk("ICW3 = 04h (Slave connected to Master IR2)", pic.icw3 == 0x04, f"ICW3 = {pic.icw3:02X}h" if pic.icw3 is not None else "None"),
        _chk("ICW4 = 01h (8086 mode)", pic.icw4 == 0x01, f"ICW4 = {pic.icw4:02X}h" if pic.icw4 is not None else "None"),
    ]


def _verify_u4_04(cpu: CPU8086) -> list[dict[str, Any]]:
    pic = cpu.bus.pic
    # Base 80h -> IR5 vector = 85h -> IVT offset = 85h * 4 = 0214h
    return [
        _chk("8259A initialized with vector base 80h", pic.init_state == "READY" and pic.vector_base == 0x80, f"Base = {pic.vector_base:02X}h"),
        _chk("AL holds IR5 vector type 85h", cpu.get_reg("AL") == 0x85, f"AL = {cpu.get_reg('AL'):02X}h"),
        _chk("BX holds IVT byte offset 0214h ((80h+5)*4)", cpu.get_reg("BX") == 0x0214, f"BX = {cpu.get_reg('BX'):04X}h"),
    ]


def _verify_u4_05(cpu: CPU8086) -> list[dict[str, Any]]:
    pic = cpu.bus.pic
    ppi = cpu.bus.ppi
    checks = [
        _chk("Main code initialized 8259A & enabled IF=1", pic.init_state == "READY" and cpu.flags["IF"] == 1, f"PIC={pic.init_state}, IF={cpu.flags['IF']}"),
        _chk("Program defines MY_ISR label", "MY_ISR" in cpu.labels, f"Labels: {list(cpu.labels.keys())}"),
    ]
    if pic.init_state == "READY" and "MY_ISR" in cpu.labels:
        # Preserve sentinel in AX/DX to verify PUSH/POP context preservation
        cpu.set_reg("AX", 0xCAFE)
        cpu.set_reg("DX", 0x1234)
        trig = pic.trigger_ir(0, cpu_if=bool(cpu.flags["IF"]))
        isr_was_set = bool(pic.isr & 0x01)
        checks.append(_chk("Triggering IR0 accepted & set ISR bit 0", trig["accepted"] and isr_was_set, trig["reason"]))
        if trig["accepted"]:
            cpu.invoke_isr("MY_ISR")
            cpu.run(max_steps=500)
            checks.append(_chk("ISR sent EOI (20h) clearing ISR bit 0", (pic.isr & 0x01) == 0, f"ISR after MY_ISR = {pic.isr:02X}h"))
            checks.append(_chk("ISR lit Port A LEDs (FFh)", ppi.port_a_out == 0xFF, f"PA = {ppi.port_a_out:02X}h"))
            checks.append(_chk("ISR preserved AX & DX via PUSH/POP", cpu.get_reg("AX") == 0xCAFE and cpu.get_reg("DX") == 0x1234, f"AX={cpu.get_reg('AX'):04X}h, DX={cpu.get_reg('DX'):04X}h"))
            checks.append(_chk("IRET restored IF=1", cpu.flags["IF"] == 1, f"IF={cpu.flags['IF']}"))
    return checks


# =====================================================================
# UNIT 5: INTEGRATED BOSS INTERFACING (Labs 20–24)
# =====================================================================

def _verify_u5_01(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    c0 = cpu.bus.pit.counters[0]
    return [
        _chk("8255 (0400h +2) Port A=OUT with 55h", p.dir_a == "OUT" and p.port_a_out == 0x55, f"PA={p.dir_a} {p.port_a_out:02X}h"),
        _chk("8253 (0410h +2) Counter 0 Mode 3 Square Wave", c0.configured and c0.mode == 3, f"C0 mode={c0.mode}"),
        _chk("8253 Counter 0 outputs 2000 Hz (N=500 @ 1 MHz)", c0.count_loaded and c0.effective_count == 500, f"N={c0.effective_count}, f={c0.output_freq_hz} Hz"),
    ]


def _verify_u5_02(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    pic = cpu.bus.pic
    return [
        _chk("Odd-bank 8255 (0501h +2) mirrored PA(69h) -> PB", p.dir_a == "IN" and p.dir_b == "OUT" and p.port_b_out == 0x69, f"PA={p.dir_a}, PB={p.dir_b} {p.port_b_out:02X}h"),
        _chk("Odd-bank 8259 (0041h +2) READY at vector 60h", pic.init_state == "READY" and pic.vector_base == 0x60, f"State={pic.init_state}, base={pic.vector_base:02X}h"),
        _chk("8259 IMR unmasked IR1 only (FDh)", pic.imr == 0xFD, f"IMR={pic.imr:02X}h"),
    ]


def _verify_u5_03(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    c0 = cpu.bus.pit.counters[0]
    pic = cpu.bus.pic
    return [
        _chk("8-bit 8255 (0200h +1): PA=0Fh, PC0=1 via BSR", p.port_a_out == 0x0F and (p.port_c_out & 1) == 1, f"PA={p.port_a_out:02X}h, PC={p.port_c_out:02X}h"),
        _chk("8-bit 8253 (0210h +1): C0 Mode 2, N=250", c0.configured and c0.mode == 2 and c0.effective_count == 250, f"C0 mode={c0.mode}, N={c0.effective_count}"),
        _chk("8-bit 8259 (0220h +1): READY base 30h, IMR=FEh", pic.init_state == "READY" and pic.vector_base == 0x30 and pic.imr == 0xFE, f"PIC={pic.init_state} base={pic.vector_base:02X}h IMR={pic.imr:02X}h"),
    ]


def _verify_u5_04(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    c0 = cpu.bus.pit.counters[0]
    pic = cpu.bus.pic
    # Sensor PA=01h (alarm triggered!) -> enable 1 kHz Mode 3 buzzer on C0, set PC7 via BSR, init PIC & unmask IR2
    return [
        _chk("8255 read sensor PA & set PC7 alarm LED via BSR", p.dir_a == "IN" and (p.port_c_out & 0x80) == 0x80, f"PA={p.dir_a}, PC={p.port_c_out:02X}h"),
        _chk("8253 C0 buzzer active at 1 kHz Mode 3 (N=1000)", c0.configured and c0.mode == 3 and c0.effective_count == 1000, f"mode={c0.mode}, N={c0.effective_count}"),
        _chk("8259 READY & IR2 unmasked (IMR=FBh)", pic.init_state == "READY" and (pic.imr & 0x04) == 0, f"PIC={pic.init_state}, IMR={pic.imr:02X}h"),
    ]


def _verify_u5_05(cpu: CPU8086) -> list[dict[str, Any]]:
    p = cpu.bus.ppi
    c0 = cpu.bus.pit.counters[0]
    pic = cpu.bus.pic
    checks = [
        _chk("8255 (0600h +2) Mode 0 All Output", p.control_word == 0x80, f"CW={p.control_word:02X}h"),
        _chk("8253 (0620h +2) C0 Mode 2, 100 Hz (N=10000)", c0.configured and c0.mode == 2 and c0.effective_count == 10000, f"mode={c0.mode}, N={c0.effective_count}"),
        _chk("8259 (0080h +2) READY base 50h, IR0 unmasked, IF=1", pic.init_state == "READY" and pic.vector_base == 0x50 and (pic.imr & 1) == 0 and cpu.flags["IF"] == 1, f"base={pic.vector_base:02X}h IMR={pic.imr:02X}h IF={cpu.flags['IF']}"),
        _chk("Defines TIMER_ISR label", "TIMER_ISR" in cpu.labels, f"Labels: {list(cpu.labels.keys())}"),
    ]
    if pic.init_state == "READY" and "TIMER_ISR" in cpu.labels:
        cpu.set_reg("AX", 0xAAAA)
        cpu.set_reg("DX", 0x5555)
        trig = pic.trigger_ir(0, cpu_if=True)
        checks.append(_chk("IR0 vector = 50h (IVT 0000:0140h)", trig["accepted"] and trig["vector_type"] == 0x50, trig["reason"]))
        if trig["accepted"]:
            cpu.invoke_isr("TIMER_ISR")
            cpu.run(max_steps=500)
            checks.append(_chk("TIMER_ISR set PC0=1 via BSR", (p.port_c_out & 1) == 1, f"PC={p.port_c_out:02X}h"))
            checks.append(_chk("TIMER_ISR sent Specific EOI (60h) clearing ISR0", (pic.isr & 1) == 0 and pic.last_ocw2 is not None and pic.last_ocw2["word"] == 0x60, f"ISR={pic.isr:02X}h, last_ocw2={pic.last_ocw2}"))
            checks.append(_chk("TIMER_ISR preserved AX & DX and returned via IRET", cpu.get_reg("AX") == 0xAAAA and cpu.get_reg("DX") == 0x5555 and cpu.flags["IF"] == 1, f"AX={cpu.get_reg('AX'):04X}h, DX={cpu.get_reg('DX'):04X}h, IF={cpu.flags['IF']}"))
    return checks


# =====================================================================
# ALL 24 LAB DEFINITIONS
# =====================================================================

LABS: list[LabDef] = [
    # --- UNIT 1 ---
    LabDef(
        id="u1_01_mov_regs",
        number=1,
        unit=1,
        unit_name="Unit 1: 8086 Basics",
        topic="8086_registers",
        title="Registers & Byte Halves (MOV / XCHG)",
        difficulty="Beginner",
        objective="Load AX with 1234h and BX with 5678h, then copy AL into CL and BH into CH.",
        hardware_brief="Pure CPU register lab — no external peripherals required.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 1: Registers & 8-bit Halves
MOV AX, 1234h
; TODO: Load BX with 5678h
; TODO: Copy AL -> CL and BH -> CH
HLT
""",
        solution_code="""; Lab 1 Reference Solution
MOV AX, 1234h
MOV BX, 5678h
MOV CL, AL
MOV CH, BH
HLT
""",
        hints=[
            "Use `MOV BX, 5678h` to load the 16-bit BX register.",
            "AL is the low byte of AX (34h) and BH is the high byte of BX (56h).",
        ],
        verifier=_verify_u1_01,
    ),
    LabDef(
        id="u1_02_alu_flags",
        number=2,
        unit=1,
        unit_name="Unit 1: 8086 Basics",
        topic="8086_alu_flags",
        title="ALU Arithmetic & Status Flags (ZF / CF)",
        difficulty="Beginner",
        objective="Compute DX = 20 + 30 (50 decimal), then add 0FFh + 01h in AL so AL becomes 00h with both ZF=1 and CF=1.",
        hardware_brief="Watch the live CPU Flags LEDs (ZF, CF, SF, OF) update on every step.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 2: ALU & Flags
MOV DX, 20
; TODO: Add 30 to DX
; TODO: Load AL with 0FFh and ADD AL, 01h to trigger ZF=1 and CF=1
HLT
""",
        solution_code="""; Lab 2 Reference Solution
MOV DX, 20
ADD DX, 30
MOV AL, 0FFh
ADD AL, 01h
HLT
""",
        hints=[
            "In Intel syntax, hex numbers starting with A-F need a leading 0: `0FFh`.",
            "`ADD AL, 01h` wraps 0FFh -> 00h, setting both Carry (CF=1) and Zero (ZF=1).",
        ],
        verifier=_verify_u1_02,
    ),
    LabDef(
        id="u1_03_loops_masks",
        number=3,
        unit=1,
        unit_name="Unit 1: 8086 Basics",
        topic="8086_loops_bits",
        title="LOOP Summation & Bit Masking/Shifting",
        difficulty="Beginner",
        objective="Use `LOOP` with CX=10 to sum 1..10 into AX (result 55). Also take BL=0A5h, mask upper nibble (`AND BL, 0F0h`), and shift right 4 bits (`SHR BL, 4`) so BL=0Ah.",
        hardware_brief="Bit masking & shifting are essential for reading 8255A switch nibbles.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 3: LOOP & Bit Masking
MOV AX, 0
MOV CX, 10
SUM_LOOP:
    ADD AX, CX
    LOOP SUM_LOOP

MOV BL, 0A5h
; TODO: Mask upper nibble of BL and shift right by 4 -> BL = 0Ah
HLT
""",
        solution_code="""; Lab 3 Reference Solution
MOV AX, 0
MOV CX, 10
SUM_LOOP:
    ADD AX, CX
    LOOP SUM_LOOP

MOV BL, 0A5h
AND BL, 0F0h
SHR BL, 4
HLT
""",
        hints=[
            "`AND BL, 0F0h` clears the lower 4 bits, leaving 0A0h.",
            "`SHR BL, 4` shifts 0A0h right 4 times to produce 0Ah.",
        ],
        verifier=_verify_u1_03,
    ),
    LabDef(
        id="u1_04_stack_procs",
        number=4,
        unit=1,
        unit_name="Unit 1: 8086 Basics",
        topic="8086_stack_proc",
        title="Stack Context Save & Procedures (CALL / RET)",
        difficulty="Beginner",
        objective="Set AX=21, BX=0BEEFh. Call a procedure `DOUBLE_AX` that saves/restores BX on the stack (`PUSH BX` / `POP BX`) while doubling AX (`ADD AX, AX`) so AX=42 and BX remains 0BEEFh.",
        hardware_brief="Saving registers on the stack prepares you for writing 8259A ISRs.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 4: Stack & Procedures
MOV AX, 21
MOV BX, 0BEEFh
CALL DOUBLE_AX
HLT

DOUBLE_AX:
    ; TODO: PUSH BX, modify BX temporarily, double AX, POP BX, RET
    RET
""",
        solution_code="""; Lab 4 Reference Solution
MOV AX, 21
MOV BX, 0BEEFh
CALL DOUBLE_AX
HLT

DOUBLE_AX:
    PUSH BX
    MOV BX, AX
    ADD AX, BX
    POP BX
    RET
""",
        hints=[
            "Every `PUSH BX` must be paired with a matching `POP BX` before `RET`.",
            "Double AX with `ADD AX, AX` or `SHL AX, 1`.",
        ],
        verifier=_verify_u1_04,
    ),

    # --- UNIT 2: 8255A PPI ---
    LabDef(
        id="u2_01_ppi_mode0_leds",
        number=5,
        unit=2,
        unit_name="Unit 2: 8255A PPI",
        topic="8255_mode_set",
        title="8255A Mode 0 LED Output",
        difficulty="Beginner",
        objective="Configure the 8255A (Even Bank: PA=0300h, PB=0302h, PC=0304h, CTRL=0306h) in Mode 0 with all ports Output (80h), then write alternating LED pattern 0AAh to Port A.",
        hardware_brief="8255A on Even Bank (+2): Port A=0300h, Port B=0302h, Port C=0304h, Control=0306h.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 5: 8255A Mode 0 Output to Port A LEDs
; Ports: PA=0300h, PB=0302h, PC=0304h, CTRL=0306h
MOV DX, 0306h
; TODO: Write Mode 0 all-output control word (80h)
; TODO: Write 0AAh to Port A (0300h)
HLT
""",
        solution_code="""; Lab 5 Reference Solution
MOV DX, 0306h
MOV AL, 80h
OUT DX, AL

MOV DX, 0300h
MOV AL, 0AAh
OUT DX, AL
HLT
""",
        hints=[
            "Mode 0 All-Output control word is `1000_0000b` = `80h`.",
            "Port addresses > 0FFh require indirect `OUT DX, AL`.",
        ],
        verifier=_verify_u2_01,
    ),
    LabDef(
        id="u2_02_ppi_switches_mask",
        number=6,
        unit=2,
        unit_name="Unit 2: 8255A PPI",
        topic="8255_mode_set",
        title="Reading Port A Switches & Lower-Nibble Masking",
        difficulty="Beginner",
        objective="Configure 8255A Mode 0 with Port A=Input and Port B=Output (90h). Read Port A (switches preset to 0D5h), mask off the upper 4 bits (`AND AL, 0Fh`), and display the result (05h) on Port B.",
        hardware_brief="8255A Even Bank: PA=0300h (preset switches = D5h), PB=0302h, CTRL=0306h.",
        bus_config=DEFAULT_BUS,
        initial_inputs={"port_a": 0xD5},
        starter_code="""; Lab 6: Read Port A Switches -> Mask Low Nibble -> Output Port B
; Initial PA switches = 0D5h -> Expected PB = 05h
MOV DX, 0306h
MOV AL, 90h
OUT DX, AL
; TODO: IN AL from PA (0300h), AND AL, 0Fh, OUT to PB (0302h)
HLT
""",
        solution_code="""; Lab 6 Reference Solution
MOV DX, 0306h
MOV AL, 90h
OUT DX, AL

MOV DX, 0300h
IN AL, DX
AND AL, 0Fh

MOV DX, 0302h
OUT DX, AL
HLT
""",
        hints=[
            "Control word `90h` = `1001_0000b`: D7=1 (Mode Set), D4=1 (PA=In), D1=0 (PB=Out).",
            "Read Port A with `MOV DX, 0300h` then `IN AL, DX`.",
        ],
        verifier=_verify_u2_02,
    ),
    LabDef(
        id="u2_03_ppi_bsr_toggle",
        number=7,
        unit=2,
        unit_name="Unit 2: 8255A PPI",
        topic="8255_bsr",
        title="8255A BSR Single-Bit Port C Control",
        difficulty="Intermediate",
        objective="Configure 8255A Mode 0 All Output (80h). Using BSR commands to CTRL (0306h) ONLY: (1) Set PC5, (2) Set PC2, (3) Reset PC5. Final Port C must be 04h.",
        hardware_brief="BSR format (D7=0): `0000_BBB_S` written to Control Register (0306h).",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 7: Port C Bit Set/Reset (BSR)
MOV DX, 0306h
MOV AL, 80h
OUT DX, AL
; TODO: BSR Set PC5 (0Bh), BSR Set PC2 (05h), BSR Reset PC5 (0Ah)
HLT
""",
        solution_code="""; Lab 7 Reference Solution
MOV DX, 0306h
MOV AL, 80h
OUT DX, AL

MOV AL, 0Bh     ; BSR Set PC5 (0000_101_1b)
OUT DX, AL
MOV AL, 05h     ; BSR Set PC2 (0000_010_1b)
OUT DX, AL
MOV AL, 0Ah     ; BSR Reset PC5 (0000_101_0b)
OUT DX, AL
HLT
""",
        hints=[
            "PC5 is bit 5 (`101b`): Set = `0000_1011b` (`0Bh`), Reset = `0000_1010b` (`0Ah`).",
            "PC2 is bit 2 (`010b`): Set = `0000_0101b` (`05h`). All BSR bytes go to CTRL `0306h`!",
        ],
        verifier=_verify_u2_03,
    ),
    LabDef(
        id="u2_04_ppi_copy_loop",
        number=8,
        unit=2,
        unit_name="Unit 2: 8255A PPI",
        topic="8255_mode_set",
        title="Port A to Port B Inverted LED Mirror",
        difficulty="Intermediate",
        objective="Configure 8255A with PA=In, PB=Out (90h). Read switches from Port A (preset 3Ch), invert all 8 bits (`NOT AL`), and output to Port B (expected 0C3h).",
        hardware_brief="Active-low LED drivers often require inverting switch bytes before writing.",
        bus_config=DEFAULT_BUS,
        initial_inputs={"port_a": 0x3C},
        starter_code="""; Lab 8: Port A -> NOT -> Port B
; Initial PA = 3Ch -> Expected PB = 0C3h
; TODO: Init 8255A (90h), read PA, NOT AL, write PB
HLT
""",
        solution_code="""; Lab 8 Reference Solution
MOV DX, 0306h
MOV AL, 90h
OUT DX, AL

MOV DX, 0300h
IN AL, DX
NOT AL

MOV DX, 0302h
OUT DX, AL
HLT
""",
        hints=[
            "`NOT AL` flips every bit in AL (`3Ch` -> `0C3h`).",
        ],
        verifier=_verify_u2_04,
    ),
    LabDef(
        id="u2_05_ppi_split_portc",
        number=9,
        unit=2,
        unit_name="Unit 2: 8255A PPI",
        topic="8255_mode_set",
        title="Split Port C (PC7–PC4 Input, PC3–PC0 Output)",
        difficulty="Intermediate",
        objective="Configure 8255A Mode 0 with PA=Out, PB=Out, PC Upper=Input, PC Lower=Output (CW = 88h). Read Port C (PCU switches preset 0A0h), shift upper nibble right by 4, and write to Port C so PC3–PC0 show 0Ah.",
        hardware_brief="D3 controls Port C Upper (PC7–PC4); D0 controls Port C Lower (PC3–PC0).",
        bus_config=DEFAULT_BUS,
        initial_inputs={"port_c": 0xA0},
        starter_code="""; Lab 9: Split Port C Control (PCU=In, PCL=Out)
; Initial PC = 0A0h -> Expected PCL output = 0Ah
; TODO: Write 88h to CTRL (0306h), read PC (0304h), SHR AL, 4, write PC
HLT
""",
        solution_code="""; Lab 9 Reference Solution
MOV DX, 0306h
MOV AL, 88h     ; 1000_1000b: PA=Out, PCU=In, PB=Out, PCL=Out
OUT DX, AL

MOV DX, 0304h
IN AL, DX
SHR AL, 4
OUT DX, AL
HLT
""",
        hints=[
            "Control word `1000_1000b` = `88h` sets D3=1 (PCU Input) and D0=0 (PCL Output).",
            "Reading Port C gets `0A0h`; `SHR AL, 4` moves upper nibble into lower nibble (`0Ah`).",
        ],
        verifier=_verify_u2_05,
    ),

    # --- UNIT 3: 8253 PIT ---
    LabDef(
        id="u3_01_pit_mode3_sqwave",
        number=10,
        unit=3,
        unit_name="Unit 3: 8253 PIT",
        topic="8253_control",
        title="8253 Mode 3: 1 kHz Square Wave Generator",
        difficulty="Beginner",
        objective="Configure 8253 Counter 0 (C0=0310h, CTRL=0316h, CLK=1 MHz) in Mode 3 Square Wave, LSB then MSB, Binary (36h), and load N = 1000 (03E8h) to produce a 1 kHz square wave.",
        hardware_brief="8253 Even Bank (+2): C0=0310h, C1=0312h, C2=0314h, Control=0316h. CLK = 1 MHz.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 10: 8253 Counter 0 Mode 3 Square Wave (1 kHz from 1 MHz)
; N = 1,000,000 / 1,000 = 1000 = 03E8h (LSB=0E8h, MSB=03h)
MOV DX, 0316h
; TODO: Send Control Word 36h
; TODO: Write LSB (0E8h) then MSB (03h) to Counter 0 (0310h)
HLT
""",
        solution_code="""; Lab 10 Reference Solution
MOV DX, 0316h
MOV AL, 36h     ; SC=00 (C0), RL=11 (LSB+MSB), M=011 (Mode 3), BCD=0
OUT DX, AL

MOV DX, 0310h
MOV AL, 0E8h    ; LSB of 03E8h
OUT DX, AL
MOV AL, 03h     ; MSB of 03E8h
OUT DX, AL
HLT
""",
        hints=[
            "Counter 0, LSB then MSB, Mode 3, Binary = `00_11_011_0b` = `36h`.",
            "Always write the LSB (`0E8h`) FIRST, then the MSB (`03h`) to port `0310h`.",
        ],
        verifier=_verify_u3_01,
    ),
    LabDef(
        id="u3_02_pit_mode2_rate",
        number=11,
        unit=3,
        unit_name="Unit 3: 8253 PIT",
        topic="8253_control",
        title="8253 Mode 2: 10 kHz Rate Generator (Counter 1)",
        difficulty="Beginner",
        objective="Configure 8253 Counter 1 (C1=0312h, CTRL=0316h, CLK=1 MHz) in Mode 2 Rate Generator (Binary) with count N = 100 (64h) to produce periodic 10 kHz pulses.",
        hardware_brief="Since N=100 fits in 8 bits, you can use RL=01 (LSB only, CW=54h) or RL=11 (LSB+MSB, CW=74h).",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 11: 8253 Counter 1 Mode 2 Rate Generator (10 kHz)
; N = 1,000,000 / 10,000 = 100 = 64h
; TODO: Write CW to 0316h, then load count to C1 (0312h)
HLT
""",
        solution_code="""; Lab 11 Reference Solution
MOV DX, 0316h
MOV AL, 54h     ; SC=01 (C1), RL=01 (LSB only), M=010 (Mode 2), BCD=0
OUT DX, AL

MOV DX, 0312h
MOV AL, 64h     ; 100 decimal
OUT DX, AL
HLT
""",
        hints=[
            "Counter 1 is `SC=01`, Mode 2 is `010`, Binary is `0`.",
            "LSB-only CW is `01_01_010_0b` = `54h`, then send `64h` to `0312h`.",
        ],
        verifier=_verify_u3_02,
    ),
    LabDef(
        id="u3_03_pit_lsb_msb_max",
        number=12,
        unit=3,
        unit_name="Unit 3: 8253 PIT",
        topic="8253_timing",
        title="8253 Maximum 16-Bit Binary Count (0000h = 65536)",
        difficulty="Intermediate",
        objective="Configure Counter 2 (C2=0314h, CTRL=0316h) in Mode 3 Square Wave, LSB then MSB, Binary (0B6h), and load 0000h to achieve the maximum division ratio N = 65536.",
        hardware_brief="On the Intel 8253, loading 0000h in Binary mode divides by 65,536 (lowest single-counter frequency).",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 12: Max Binary Count on Counter 2
; TODO: CW = 0B6h -> 0316h, then LSB=00h and MSB=00h -> 0314h
HLT
""",
        solution_code="""; Lab 12 Reference Solution
MOV DX, 0316h
MOV AL, 0B6h    ; SC=10 (C2), RL=11 (LSB+MSB), M=011 (Mode 3), BCD=0
OUT DX, AL

MOV DX, 0314h
MOV AL, 00h
OUT DX, AL
OUT DX, AL
HLT
""",
        hints=[
            "Counter 2 (`10`), LSB+MSB (`11`), Mode 3 (`011`), Binary (`0`) = `1011_0110b` = `0B6h`.",
            "Send `00h` twice to Counter 2 (`0314h`) to complete the 16-bit reload.",
        ],
        verifier=_verify_u3_03,
    ),
    LabDef(
        id="u3_04_pit_bcd_delay",
        number=13,
        unit=3,
        unit_name="Unit 3: 8253 PIT",
        topic="8253_timing",
        title="8253 Mode 0: 5 ms BCD Delay Timer",
        difficulty="Intermediate",
        objective="Configure Counter 0 (C0=0310h, CTRL=0316h, CLK=1 MHz) in Mode 0 (Interrupt on Terminal Count), LSB then MSB, **BCD mode** (`D0=1`), and load BCD 5000 (`5000h`: LSB=00h, MSB=50h) for a 5.0 ms delay.",
        hardware_brief="In BCD mode, each hex nibble represents a decimal digit 0–9 (5000 decimal = 5000h).",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 13: 5 ms One-Time Delay in Mode 0 BCD
; N = 0.005 s * 1,000,000 Hz = 5000 -> BCD 5000h (LSB=00h, MSB=50h)
; TODO: Write CW 31h to 0316h, then LSB=00h and MSB=50h to 0310h
HLT
""",
        solution_code="""; Lab 13 Reference Solution
MOV DX, 0316h
MOV AL, 31h     ; SC=00 (C0), RL=11 (LSB+MSB), M=000 (Mode 0), BCD=1
OUT DX, AL

MOV DX, 0310h
MOV AL, 00h     ; BCD LSB
OUT DX, AL
MOV AL, 50h     ; BCD MSB
OUT DX, AL
HLT
""",
        hints=[
            "Counter 0 (`00`), LSB+MSB (`11`), Mode 0 (`000`), BCD (`1`) = `0011_0001b` = `31h`.",
            "5000 in BCD is literally `5000h`, so LSB = `00h` and MSB = `50h`.",
        ],
        verifier=_verify_u3_04,
    ),
    LabDef(
        id="u3_05_pit_cascade_delay",
        number=14,
        unit=3,
        unit_name="Unit 3: 8253 PIT",
        topic="8253_timing",
        title="Cascaded 8253 Counters for 1 Hz (1-Second) Tick",
        difficulty="Advanced",
        objective="A single binary counter maxes out at 65,536, so generating 1 Hz from 1 MHz (N=1,000,000) requires cascading! Configure Counter 0 in Mode 2 (N0=1000 = 03E8h) and Counter 1 in Mode 3 (N1=1000 = 03E8h) so N0 * N1 = 1,000,000.",
        hardware_brief="OUT0 feeds CLK1 physically: f_out1 = f_in / (N0 * N1) = 1 MHz / 1,000,000 = 1 Hz.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 14: Cascaded Counters (1 MHz -> 1 Hz)
; Counter 0: Mode 2, N0 = 1000 (03E8h) -> 1 kHz
; Counter 1: Mode 3, N1 = 1000 (03E8h) -> 1 Hz
; TODO: Configure C0 (0310h) and C1 (0312h) via CTRL (0316h)
HLT
""",
        solution_code="""; Lab 14 Reference Solution
; Counter 0: Mode 2, LSB+MSB, Binary (34h), N=1000 (03E8h)
MOV DX, 0316h
MOV AL, 34h
OUT DX, AL
MOV DX, 0310h
MOV AL, 0E8h
OUT DX, AL
MOV AL, 03h
OUT DX, AL

; Counter 1: Mode 3, LSB+MSB, Binary (76h), N=1000 (03E8h)
MOV DX, 0316h
MOV AL, 76h
OUT DX, AL
MOV DX, 0312h
MOV AL, 0E8h
OUT DX, AL
MOV AL, 03h
OUT DX, AL
HLT
""",
        hints=[
            "Counter 0 Mode 2 LSB+MSB Binary = `34h`; Counter 1 Mode 3 LSB+MSB Binary = `76h`.",
            "Any pair `(N0, N1)` with `N0 * N1 = 1,000,000` (like 1000 × 1000 or 2000 × 500) passes!",
        ],
        verifier=_verify_u3_05,
    ),

    # --- UNIT 4: 8259A PIC ---
    LabDef(
        id="u4_01_pic_single_init",
        number=15,
        unit=4,
        unit_name="Unit 4: 8259A PIC",
        topic="8259_icw1",
        title="Single 8259A Initialization (ICW1 → ICW2 → ICW4)",
        difficulty="Beginner",
        objective="Initialize a Single 8259A on Even Bank ports 0020h (A0=0) and 0022h (A0=1): Edge-triggered, Single mode, ICW4 needed (`ICW1=13h`), Vector Base `40h` (`ICW2=40h`), 8086 Normal EOI (`ICW4=01h`).",
        hardware_brief="8259A has ONLY two ports: A0=0 -> 0020h (ICW1/OCW2/OCW3), A0=1 -> 0022h (ICW2-4/OCW1).",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 15: Single 8259A Initialization
; Ports: A0=0 -> 0020h, A0=1 -> 0022h
; TODO: Write ICW1=13h to 0020h, ICW2=40h to 0022h, ICW4=01h to 0022h
HLT
""",
        solution_code="""; Lab 15 Reference Solution
MOV AL, 13h     ; ICW1: D4=1, Edge, Single (SNGL=1), IC4=1
OUT 20h, AL

MOV AL, 40h     ; ICW2: Vector base 40h (IR0=40h..IR7=47h)
OUT 22h, AL

MOV AL, 01h     ; ICW4: 8086 mode, Normal EOI (no ICW3 since SNGL=1)
OUT 22h, AL
HLT
""",
        hints=[
            "Since `SNGL=1` (Single mode), do NOT write ICW3 — jump straight from ICW2 to ICW4.",
            "Ports `< 100h` can use short `OUT 20h, AL` or `MOV DX, 0020h / OUT DX, AL`.",
        ],
        verifier=_verify_u4_01,
    ),
    LabDef(
        id="u4_02_pic_imr_mask",
        number=16,
        unit=4,
        unit_name="Unit 4: 8259A PIC",
        topic="8259_ocw1",
        title="Selective Interrupt Unmasking via OCW1 (IMR)",
        difficulty="Beginner",
        objective="Initialize the 8259A (ports 20h/22h, single mode, vector base 20h, 8086 mode), then write OCW1 (IMR) so ONLY IR0 and IR3 are enabled (unmasked = 0, masked = 1 -> 0F6h), and execute `STI`.",
        hardware_brief="In OCW1 (IMR at A0=1), bit=0 ENABLES the interrupt and bit=1 MASKS (disables) it!",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 16: 8259A IMR Selective Unmasking (IR0 & IR3 only)
CLI
MOV AL, 13h
OUT 20h, AL
MOV AL, 20h
OUT 22h, AL
MOV AL, 01h
OUT 22h, AL

; TODO: Write IMR = 0F6h (1111_0110b) to A0=1 (22h), then STI
HLT
""",
        solution_code="""; Lab 16 Reference Solution
CLI
MOV AL, 13h
OUT 20h, AL
MOV AL, 20h
OUT 22h, AL
MOV AL, 01h
OUT 22h, AL

MOV AL, 0F6h    ; 1111_0110b -> IR0=0 (enabled), IR3=0 (enabled)
OUT 22h, AL
STI
HLT
""",
        hints=[
            "Binary mask with bits 0 and 3 cleared: `1111_0110b` = `0F6h`.",
            "Don't forget `STI` so the 8086 CPU accepts maskable interrupts (`IF=1`).",
        ],
        verifier=_verify_u4_02,
    ),
    LabDef(
        id="u4_03_pic_cascade_init",
        number=17,
        unit=4,
        unit_name="Unit 4: 8259A PIC",
        topic="8259_icw1",
        title="Master 8259A Cascade Initialization (with ICW3)",
        difficulty="Intermediate",
        objective="Initialize a Master 8259A (ports 20h/22h) in **Cascade mode** (`SNGL=0` -> `ICW1=11h`), Vector Base `20h`, Slave attached to Master `IR2` (`ICW3=04h`), and 8086 mode (`ICW4=01h`).",
        hardware_brief="When SNGL=0, the 8259A state machine REQUIRES ICW3 immediately after ICW2.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 17: Master 8259A Cascade Init (Slave on IR2)
; TODO: ICW1=11h (20h), ICW2=20h (22h), ICW3=04h (22h), ICW4=01h (22h)
HLT
""",
        solution_code="""; Lab 17 Reference Solution
MOV AL, 11h     ; ICW1: Edge, Cascade (SNGL=0), IC4=1
OUT 20h, AL
MOV AL, 20h     ; ICW2: Vector base 20h
OUT 22h, AL
MOV AL, 04h     ; ICW3 (Master): bit 2 = 1 -> slave on IR2
OUT 22h, AL
MOV AL, 01h     ; ICW4: 8086 mode, Normal EOI
OUT 22h, AL
HLT
""",
        hints=[
            "Cascade mode clears D1 (`SNGL=0`): `0001_0001b` = `11h`.",
            "Master ICW3 is a bitmask: slave on IR2 = `0000_0100b` = `04h`.",
        ],
        verifier=_verify_u4_03,
    ),
    LabDef(
        id="u4_04_pic_ivt_math",
        number=18,
        unit=4,
        unit_name="Unit 4: 8259A PIC",
        topic="8259_ivt",
        title="8259A Vector Base & IVT Offset Lookup",
        difficulty="Intermediate",
        objective="Initialize the 8259A (ports 20h/22h, Single, 8086) with Vector Base `80h`. Compute the interrupt type of `IR5` in `AL` (`85h`) and its 8086 IVT byte offset `(85h * 4)` in `BX` (`0214h`).",
        hardware_brief="Every 8086 IVT entry is 4 bytes (IP + CS) in segment 0000h: Offset = (Base + IRn) * 4.",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 18: Vector Base 80h & IVT Offset for IR5
MOV AL, 13h
OUT 20h, AL
MOV AL, 80h
OUT 22h, AL
MOV AL, 01h
OUT 22h, AL

; TODO: Put IR5 vector type (85h) in AL, and IVT offset (85h * 4 = 0214h) in BX
HLT
""",
        solution_code="""; Lab 18 Reference Solution
MOV AL, 13h
OUT 20h, AL
MOV AL, 80h
OUT 22h, AL
MOV AL, 01h
OUT 22h, AL

MOV AL, 80h
ADD AL, 5       ; AL = 85h (IR5 vector type)
MOV BX, 0
MOV BL, AL
SHL BX, 2       ; BX = 85h * 4 = 0214h (IVT address 0000:0214h)
HLT
""",
        hints=[
            "IR5 type = `80h + 5 = 85h`.",
            "Multiplying by 4 is a left shift by 2 (`SHL BX, 2`): `0085h << 2 = 0214h`.",
        ],
        verifier=_verify_u4_04,
    ),
    LabDef(
        id="u4_05_pic_full_isr",
        number=19,
        unit=4,
        unit_name="Unit 4: 8259A PIC",
        topic="8259_ocw2",
        title="Complete 8086 ISR with PUSH/POP + EOI (20h) + IRET",
        difficulty="Advanced",
        objective="Initialize 8255A (Mode 0 All Out at 0306h) and 8259A (ports 20h/22h, Single, base 40h, 8086, unmask IR0), enable interrupts (`STI`), and `HLT`. Write an ISR at label `MY_ISR:` that saves AX & DX, lights all 8 LEDs (`0FFh`) on Port A (`0300h`), sends Non-Specific EOI (`20h`) to `20h`, restores DX & AX, and returns via `IRET`.",
        hardware_brief="The grader will actually fire hardware IR0 and invoke your `MY_ISR:` to verify context preservation and ISR bit clearing!",
        bus_config=DEFAULT_BUS,
        initial_inputs={},
        starter_code="""; Lab 19: Complete Hardware ISR with EOI & IRET
CLI
MOV DX, 0306h
MOV AL, 80h
OUT DX, AL

MOV AL, 13h
OUT 20h, AL
MOV AL, 40h
OUT 22h, AL
MOV AL, 01h
OUT 22h, AL
MOV AL, 0FEh    ; Unmask IR0
OUT 22h, AL
STI
HLT

MY_ISR:
    ; TODO: PUSH AX, PUSH DX
    ; TODO: Write 0FFh to 8255 Port A (0300h)
    ; TODO: Send Non-Specific EOI (20h) to 8259 A0=0 (20h)
    ; TODO: POP DX, POP AX, IRET
    IRET
""",
        solution_code="""; Lab 19 Reference Solution
CLI
MOV DX, 0306h
MOV AL, 80h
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

MY_ISR:
    PUSH AX
    PUSH DX
    MOV DX, 0300h
    MOV AL, 0FFh
    OUT DX, AL
    MOV AL, 20h     ; Non-Specific EOI
    OUT 20h, AL
    POP DX
    POP AX
    IRET
""",
        hints=[
            "Pop registers in REVERSE order of pushing (`PUSH AX / PUSH DX` -> `POP DX / POP AX`).",
            "Non-Specific EOI (`20h`) MUST go to `A0=0` (`20h`), NOT `22h`!",
        ],
        verifier=_verify_u4_05,
    ),

    # --- UNIT 5: INTEGRATED BOSS INTERFACING ---
    LabDef(
        id="u5_01_boss_even_bank",
        number=20,
        unit=5,
        unit_name="Unit 5: Integrated Boss Labs",
        topic="boss_even_bank",
        title="Boss 1: Custom Even-Bank 8255 + 8253 Rig",
        difficulty="Advanced",
        objective="Hardware is decoded on 8086 Even Bank (+2): 8255A at `0400h..0406h` and 8253 (1 MHz) at `0410h..0416h`. Configure 8255A Mode 0 All Output and light `55h` on Port A, AND program 8253 Counter 0 for a 2 kHz Mode 3 square wave (N=500 = 01F4h).",
        hardware_brief="8255A: PA=0400h, CTRL=0406h | 8253: C0=0410h, CTRL=0416h (CLK=1 MHz).",
        bus_config={"ppi_base": 0x0400, "ppi_step": 2, "pit_base": 0x0410, "pit_step": 2, "pit_clock_hz": 1_000_000.0, "pic_base": 0x0020, "pic_step": 2},
        initial_inputs={},
        starter_code="""; Lab 20 (Boss 1): Even-Bank 8255 (0400h) + 8253 (0410h)
; 1) 8255A All-Out -> write 55h to PA (0400h)
; 2) 8253 C0 Mode 3 Square Wave, 2 kHz @ 1 MHz (N=500 = 01F4h)
HLT
""",
        solution_code="""; Lab 20 Reference Solution
MOV DX, 0406h
MOV AL, 80h
OUT DX, AL
MOV DX, 0400h
MOV AL, 55h
OUT DX, AL

MOV DX, 0416h
MOV AL, 36h
OUT DX, AL
MOV DX, 0410h
MOV AL, 0F4h
OUT DX, AL
MOV AL, 01h
OUT DX, AL
HLT
""",
        hints=[
            "Notice the custom decoded ports: 8255 CTRL is `0406h`, 8253 CTRL is `0416h`.",
            "500 decimal = `01F4h` -> write LSB `0F4h` first, then MSB `01h` to `0410h`.",
        ],
        verifier=_verify_u5_01,
    ),
    LabDef(
        id="u5_02_boss_odd_bank",
        number=21,
        unit=5,
        unit_name="Unit 5: Integrated Boss Labs",
        topic="boss_odd_bank",
        title="Boss 2: Odd-Bank 8255 + 8259 System (BHE#=0)",
        difficulty="Advanced",
        objective="Peripherals sit on the 8086 Odd Bank (+2 odd): 8255A at `0501h` (PA=0501h, PB=0503h, PC=0505h, CTRL=0507h) and 8259A at `0041h` (A0=0) & `0043h` (A0=1). Configure 8255 PA=In/PB=Out and copy PA switches (`69h`) to PB. Initialize 8259 Single 8086 mode at vector `60h` and unmask ONLY IR1 (`0FDh`).",
        hardware_brief="Odd-bank ports are ALWAYS odd numbers stepping by +2!",
        bus_config={"ppi_base": 0x0501, "ppi_step": 2, "pit_base": 0x0511, "pit_step": 2, "pit_clock_hz": 1_000_000.0, "pic_base": 0x0041, "pic_step": 2},
        initial_inputs={"port_a": 0x69},
        starter_code="""; Lab 21 (Boss 2): Odd-Bank 8255 (0501h..0507h) + 8259 (0041h, 0043h)
; TODO: Init 8255 (90h), copy PA -> PB
; TODO: Init 8259 (ICW1=13h, ICW2=60h, ICW4=01h, IMR=0FDh)
HLT
""",
        solution_code="""; Lab 21 Reference Solution
MOV DX, 0507h
MOV AL, 90h
OUT DX, AL
MOV DX, 0501h
IN AL, DX
MOV DX, 0503h
OUT DX, AL

MOV AL, 13h
OUT 41h, AL
MOV AL, 60h
OUT 43h, AL
MOV AL, 01h
OUT 43h, AL
MOV AL, 0FDh
OUT 43h, AL
HLT
""",
        hints=[
            "8255 Odd-Bank ports: PA=`0501h`, PB=`0503h`, PC=`0505h`, CTRL=`0507h`.",
            "8259 Odd-Bank ports: A0=0 is `0041h`, A0=1 is `0043h`. Unmasking IR1 only = `1111_1101b` = `0FDh`.",
        ],
        verifier=_verify_u5_02,
    ),
    LabDef(
        id="u5_03_boss_8bit_trio",
        number=22,
        unit=5,
        unit_name="Unit 5: Integrated Boss Labs",
        topic="boss_8bit_trio",
        title="Boss 3: Full 8-Bit Contiguous 3-Chip Boot",
        difficulty="Advanced",
        objective="All three chips sit on an 8-bit contiguous (+1) bus: 8255A at `0200h..0203h`, 8253 at `0210h..0213h`, 8259A at `0220h..0221h`. (1) Set 8255 All Out, write `0Fh` to PA, set PC0 via BSR (`01h`). (2) Set 8253 C0 Mode 2 Binary N=250 (`0FAh`). (3) Init 8259 Single 8086 base `30h`, unmask IR0 (`0FEh`).",
        hardware_brief="Contiguous +1 addressing: 8255 CTRL=0203h, 8253 CTRL=0213h, 8259 A0=0/1 = 0220h/0221h.",
        bus_config={"ppi_base": 0x0200, "ppi_step": 1, "pit_base": 0x0210, "pit_step": 1, "pit_clock_hz": 1_000_000.0, "pic_base": 0x0220, "pic_step": 1},
        initial_inputs={},
        starter_code="""; Lab 22 (Boss 3): 8-Bit Contiguous Bus (+1) — All Three Chips
; 8255: 0200h..0203h | 8253: 0210h..0213h | 8259: 0220h..0221h
; TODO: Bring up all three chips!
HLT
""",
        solution_code="""; Lab 22 Reference Solution
; 8255A
MOV DX, 0203h
MOV AL, 80h
OUT DX, AL
MOV AL, 01h     ; BSR Set PC0
OUT DX, AL
MOV DX, 0200h
MOV AL, 0Fh
OUT DX, AL

; 8253 PIT (C0 Mode 2, LSB only, N=250 = 0FAh)
MOV DX, 0213h
MOV AL, 14h
OUT DX, AL
MOV DX, 0210h
MOV AL, 0FAh
OUT DX, AL

; 8259A PIC (ports > FFh, must use DX!)
MOV DX, 0220h
MOV AL, 13h
OUT DX, AL
MOV DX, 0221h
MOV AL, 30h
OUT DX, AL
MOV AL, 01h
OUT DX, AL
MOV AL, 0FEh
OUT DX, AL
HLT
""",
        hints=[
            "Because the 8259A is decoded at `0220h`/`0221h` (> 0FFh), you MUST use `MOV DX, 0220h` and `OUT DX, AL`!",
            "8253 Counter 0, LSB-only, Mode 2, Binary = `00_01_010_0b` = `14h`, then write `0FAh` (250) to `0210h`.",
        ],
        verifier=_verify_u5_03,
    ),
    LabDef(
        id="u5_04_boss_alarm_ctrl",
        number=23,
        unit=5,
        unit_name="Unit 5: Integrated Boss Labs",
        topic="boss_alarm",
        title="Boss 4: Sensor-Triggered Alarm Controller",
        difficulty="Advanced",
        objective="Default Even-Bank ports (8255=0300h, 8253=0310h, 8259=0020h). Configure 8255 PA=In / PC=Out (90h). Read sensor on PA (`01h` = alarm tripped!). Test bit 0 (`TEST AL, 01h / JZ NO_ALARM`): when active, set PC7 alarm LED via BSR (`0Fh`) and start a 1 kHz Mode 3 buzzer on 8253 C0 (N=1000). Also init 8259 Single 8086 base `20h` and unmask IR2 (`0FBh`).",
        hardware_brief="Combines conditional branching, 8255 input + BSR, 8253 tone generation, and 8259 IRQ setup.",
        bus_config=DEFAULT_BUS,
        initial_inputs={"port_a": 0x01},
        starter_code="""; Lab 23 (Boss 4): Smart Alarm Controller
; Init 8255 (PA=In, PB/PC=Out -> 90h), check PA bit 0
; If bit 0 == 1: BSR Set PC7 (0Fh) + 8253 C0 1 kHz Mode 3 buzzer
; Always init 8259 (base 20h) & unmask IR2 (0FBh)
HLT
""",
        solution_code="""; Lab 23 Reference Solution
; 8259A init & unmask IR2
MOV AL, 13h
OUT 20h, AL
MOV AL, 20h
OUT 22h, AL
MOV AL, 01h
OUT 22h, AL
MOV AL, 0FBh
OUT 22h, AL

; 8255A init (PA=In, PB=Out, PC=Out)
MOV DX, 0306h
MOV AL, 90h
OUT DX, AL

; Check sensor bit 0 on PA
MOV DX, 0300h
IN AL, DX
AND AL, 01h
JZ DONE

; Alarm active: Set PC7 via BSR
MOV DX, 0306h
MOV AL, 0Fh
OUT DX, AL

; Start 1 kHz Mode 3 buzzer on 8253 C0
MOV DX, 0316h
MOV AL, 36h
OUT DX, AL
MOV DX, 0310h
MOV AL, 0E8h
OUT DX, AL
MOV AL, 03h
OUT DX, AL

DONE:
HLT
""",
        hints=[
            "BSR Set PC7 = `0000_111_1b` = `0Fh` written to `0306h`.",
            "Unmasking IR2 in OCW1 clears bit 2: `1111_1011b` = `0FBh`.",
        ],
        verifier=_verify_u5_04,
    ),
    LabDef(
        id="u5_05_boss_capstone",
        number=24,
        unit=5,
        unit_name="Unit 5: Integrated Boss Labs",
        topic="boss_capstone",
        title="Boss 5 (Capstone): Full Microprocessor Station + Specific EOI ISR",
        difficulty="Master",
        objective="Custom Even-Bank Station: 8255A at `0600h..0606h`, 8253 (1 MHz) at `0620h..0626h`, 8259A at `0080h`/`0082h`. (1) Init 8255 Mode 0 All Out (`80h`). (2) Init 8253 C0 Mode 2 Rate Gen at 100 Hz (N=10,000 = `2710h`). (3) Init 8259 Single 8086 base `50h`, unmask IR0 (`0FEh`), `STI`, `HLT`. (4) Write `TIMER_ISR:` preserving AX & DX, setting PC0 via BSR (`01h`), sending **Specific EOI for IR0 (`60h`)** to `80h`, and returning with `IRET`.",
        hardware_brief="Capstone verification executes your boot sequence, fires IR0 (vector 50h -> IVT 0000:0140h), invokes TIMER_ISR, and audits all 3 chips + CPU context!",
        bus_config={"ppi_base": 0x0600, "ppi_step": 2, "pit_base": 0x0620, "pit_step": 2, "pit_clock_hz": 1_000_000.0, "pic_base": 0x0080, "pic_step": 2},
        initial_inputs={},
        starter_code="""; Lab 24 (Capstone): Full 3-Chip Station + Specific EOI ISR
; 8255A: 0600h..0606h | 8253: 0620h..0626h | 8259A: 0080h, 0082h
CLI
; TODO: 1) Init 8255 (80h)
; TODO: 2) Init 8253 C0 Mode 2, 100 Hz (N=10000 = 2710h)
; TODO: 3) Init 8259 Single 8086 base 50h, unmask IR0 (0FEh)
STI
HLT

TIMER_ISR:
    ; TODO: Save AX & DX, BSR Set PC0 (01h to 0606h), Specific EOI IR0 (60h to 80h), restore & IRET
    IRET
""",
        solution_code="""; Lab 24 Capstone Reference Solution
CLI
; 1) 8255A Mode 0 All Output
MOV DX, 0606h
MOV AL, 80h
OUT DX, AL

; 2) 8253 Counter 0: Mode 2, LSB+MSB, Binary (34h), N=10000 (2710h) -> 100 Hz
MOV DX, 0626h
MOV AL, 34h
OUT DX, AL
MOV DX, 0620h
MOV AL, 10h     ; LSB of 2710h
OUT DX, AL
MOV AL, 27h     ; MSB of 2710h
OUT DX, AL

; 3) 8259A Single, Edge, ICW4, Vector Base 50h, Unmask IR0
MOV AL, 13h
OUT 80h, AL
MOV AL, 50h
OUT 82h, AL
MOV AL, 01h
OUT 82h, AL
MOV AL, 0FEh
OUT 82h, AL

STI
HLT

TIMER_ISR:
    PUSH AX
    PUSH DX
    MOV DX, 0606h
    MOV AL, 01h     ; BSR Set PC0
    OUT DX, AL
    MOV AL, 60h     ; Specific EOI for IR0
    OUT 80h, AL
    POP DX
    POP AX
    IRET
""",
        hints=[
            "10,000 decimal = `2710h` (`27h` * 256 + `10h` = 9984 + 16 = 10000).",
            "Specific EOI for IR0 is `60h + 0 = 60h`, sent to 8259 `A0=0` (`80h`).",
        ],
        verifier=_verify_u5_05,
    ),
]

LABS_BY_ID: dict[str, LabDef] = {lab.id: lab for lab in LABS}


def list_labs() -> list[dict[str, Any]]:
    return [lab.to_summary() for lab in LABS]


def get_lab(lab_id: str) -> LabDef:
    if lab_id not in LABS_BY_ID:
        raise KeyError(f"Unknown lab id: {lab_id}")
    return LABS_BY_ID[lab_id]


def run_and_verify_lab(lab_id: str, code: str) -> LabCheckResult:
    """Execute user assembly on a fresh virtual CPU + configured HardwareBus and grade all hardware assertions."""
    lab = get_lab(lab_id)
    bus = HardwareBus(**lab.bus_config)
    for port_name, val in lab.initial_inputs.items():
        bus.ppi.set_input_byte(port_name, val)

    cpu = CPU8086(bus=bus)
    try:
        cpu.load_program(code, reset_hardware=False)
        cpu.run(max_steps=5000)
        checks = lab.verifier(cpu)
        passed = all(c["passed"] for c in checks)
        return LabCheckResult(passed=passed, checks=checks, state=cpu.get_state(), error=None)
    except AssemblyError as exc:
        return LabCheckResult(
            passed=False,
            checks=[_chk("Assembly / Runtime", False, str(exc))],
            state=cpu.get_state(),
            error=str(exc),
        )


def format_emu8086_export(lab: LabDef, code: str) -> str:
    """Wrap user code in a clean emu8086/MASM-compatible .asm file."""
    header = (
        f"; ================================================================\n"
        f"; 8086 Live Hardware & Interfacing Studio — Exported Lab\n"
        f"; Lab {lab.number:02d}: {lab.title}\n"
        f"; {lab.unit_name}\n"
        f"; Hardware: {lab.hardware_brief}\n"
        f"; ================================================================\n"
        f"ORG 100h\n\n"
    )
    body = code.strip()
    if "ORG " in body.upper():
        return body + "\n"
    return header + body + "\n\nEND\n"
