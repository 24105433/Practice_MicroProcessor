"""Unit tests for Intel 8255A PPI, 8253 PIT, 8259A PIC models and Command Byte Lab."""

import pytest

from backend.sim.cmdbyte_lab import (
    calculate_8253_count,
    decode_8253_control,
    decode_8255_control,
    decode_8259_words,
    generate_drill,
    grade_drill,
)
from backend.sim.peripherals import HardwareBus, PIC8259, PIT8253, PPI8255, generate_8253_waveform


class TestPPI8255:
    def test_mode_set_and_port_directions(self):
        ppi = PPI8255(base_addr=0x0300, bus_step=2)
        assert ppi.port_addresses() == {
            "port_a": 0x0300,
            "port_b": 0x0302,
            "port_c": 0x0304,
            "control": 0x0306,
        }
        # 90h = 1001_0000b: PA=In, PB=Out, PCU=Out, PCL=Out
        ppi.write_offset(3, 0x90)
        assert ppi.dir_a == "IN"
        assert ppi.dir_b == "OUT"
        assert ppi.dir_c_upper == "OUT"
        assert ppi.dir_c_lower == "OUT"

        ppi.set_input_byte("A", 0xA5)
        assert ppi.read_offset(0) == 0xA5
        ppi.write_offset(1, 0x3C)
        assert ppi.read_offset(1) == 0x3C

    def test_split_port_c_directions(self):
        ppi = PPI8255()
        # 88h = 1000_1000b: PCU=IN, PCL=OUT
        ppi.write_offset(3, 0x88)
        ppi.set_input_byte("C", 0xF0)
        ppi.write_offset(2, 0x05)
        assert ppi.read_offset(2) == 0xF5

    def test_bsr_sets_and_resets_single_bits_without_disturbing_others(self):
        ppi = PPI8255()
        ppi.write_offset(3, 0x80)  # All output
        ppi.write_offset(2, 0x00)
        # Set PC5 -> 0000_101_1b = 0Bh
        ppi.write_offset(3, 0x0B)
        assert ppi.port_c_out == 0b0010_0000
        # Set PC0 -> 01h
        ppi.write_offset(3, 0x01)
        assert ppi.port_c_out == 0b0010_0001
        # Reset PC5 -> 0Ah
        ppi.write_offset(3, 0x0A)
        assert ppi.port_c_out == 0b0000_0001
        # Mode and directions untouched
        assert ppi.control_word == 0x80
        assert ppi.dir_a == "OUT"


class TestPIT8253:
    def test_mode3_lsb_then_msb_binary(self):
        pit = PIT8253(base_addr=0x0310, bus_step=2, clock_hz=1_000_000.0)
        # 36h: Counter 0, LSB then MSB, Mode 3, Binary
        pit.write_offset(3, 0x36)
        c0 = pit.counters[0]
        assert c0.configured and c0.mode == 3 and c0.rl_mode == 3 and not c0.bcd
        assert not c0.count_loaded

        # Load 1000 = 03E8h (LSB E8h then MSB 03h)
        pit.write_offset(0, 0xE8)
        assert c0.expecting_msb and not c0.count_loaded
        pit.write_offset(0, 0x03)
        assert not c0.expecting_msb and c0.count_loaded
        assert c0.raw_reload == 0x03E8
        assert c0.effective_count == 1000
        assert abs(c0.output_freq_hz - 1000.0) < 1e-6

    def test_zero_reload_means_65536_binary_and_10000_bcd(self):
        pit = PIT8253(clock_hz=1_000_000.0)
        # Binary 0000h -> 65536
        pit.write_offset(3, 0xB6)  # C2, LSB+MSB, M3, Bin
        pit.write_offset(2, 0x00)
        pit.write_offset(2, 0x00)
        assert pit.counters[2].effective_count == 65536

        # BCD 0000h -> 10000
        pit.write_offset(3, 0x31)  # C0, LSB+MSB, M0, BCD
        pit.write_offset(0, 0x00)
        pit.write_offset(0, 0x00)
        assert pit.counters[0].effective_count == 10000

    def test_sc_11_invalid_on_8253(self):
        pit = PIT8253()
        pit.write_offset(3, 0xC0)
        assert pit.last_warning is not None
        assert "invalid" in pit.last_warning.lower()

    def test_counter_latch_command_preserves_mode(self):
        pit = PIT8253()
        pit.write_offset(3, 0x36)
        pit.write_offset(0, 0x34)
        pit.write_offset(0, 0x12)
        pit.write_offset(3, 0x00)  # Latch C0
        assert pit.counters[0].mode == 3
        assert pit.read_offset(0) == 0x34
        assert pit.read_offset(0) == 0x12

    @pytest.mark.parametrize("mode", [0, 1, 2, 3, 4, 5])
    def test_waveforms_modes_0_through_5(self, mode):
        wf = generate_8253_waveform(mode, 5)
        assert wf["mode"] == mode
        assert len(wf["out"]) >= 14
        assert set(wf["out"]).issubset({0, 1})
        if mode == 3:
            # Odd N=5: 3 HIGH, 2 LOW
            assert wf["out"][:5] == [1, 1, 1, 0, 0]
        elif mode == 2:
            # Rate generator N=5: 4 HIGH, 1 LOW
            assert wf["out"][:5] == [1, 1, 1, 1, 0]


class TestPIC8259:
    def test_single_mode_icw1_icw2_icw4_and_eoi(self):
        pic = PIC8259(base_addr=0x0020, bus_step=2)
        assert pic.port_addresses() == {"a0_0": 0x0020, "a0_1": 0x0022}

        pic.write_offset(0, 0x13)  # ICW1: Edge, Single, IC4=1
        assert pic.init_state == "WAIT_ICW2"
        pic.write_offset(1, 0x40)  # ICW2: Base 40h
        assert pic.init_state == "WAIT_ICW4"  # Skipped ICW3 because SNGL=1
        pic.write_offset(1, 0x01)  # ICW4: 8086, Normal EOI
        assert pic.init_state == "READY"

        # Mask everything except IR2 -> FBh
        pic.write_offset(1, 0xFB)
        assert pic.imr == 0xFB

        # Trigger masked IR0 -> rejected
        r0 = pic.trigger_ir(0)
        assert not r0["accepted"]
        assert pic.irr & 0x01

        # Trigger unmasked IR2 -> accepted, vector 42h, IVT 0000:0108h
        r2 = pic.trigger_ir(2)
        assert r2["accepted"]
        assert r2["vector_type"] == 0x42
        assert r2["ivt_offset"] == 0x42 * 4
        assert pic.isr == 0x04

        # OCW3 read ISR vs IRR
        pic.write_offset(0, 0x0B)
        assert pic.read_offset(0) == 0x04
        pic.write_offset(0, 0x0A)
        assert pic.read_offset(0) == 0x01

        # Non-specific EOI (20h) clears ISR bit 2
        pic.write_offset(0, 0x20)
        assert pic.isr == 0x00

    def test_cascade_mode_requires_icw3_and_specific_eoi(self):
        pic = PIC8259()
        pic.write_offset(0, 0x11)  # Cascade (SNGL=0), IC4=1
        pic.write_offset(1, 0x20)  # ICW2
        assert pic.init_state == "WAIT_ICW3"
        pic.write_offset(1, 0x04)  # ICW3: slave on IR2
        assert pic.init_state == "WAIT_ICW4"
        pic.write_offset(1, 0x01)  # ICW4: 8086
        assert pic.init_state == "READY"
        assert pic.icw3 == 0x04

        pic.write_offset(1, 0x00)  # Unmask all
        r5 = pic.trigger_ir(5)
        assert r5["accepted"] and pic.isr == (1 << 5)
        # Specific EOI for IR5 = 65h
        pic.write_offset(0, 0x65)
        assert pic.isr == 0x00


class TestCmdByteLab:
    def test_decoders_and_count_math(self):
        d8255 = decode_8255_control(0x92)
        assert d8255["kind"] == "MODE_SET"
        assert d8255["decoded"]["port_a"] == "INPUT"
        assert d8255["decoded"]["port_b"] == "INPUT"

        d8253 = decode_8253_control(0x36, clock_hz=1_000_000.0, reload_raw=1000)
        assert d8253["valid"]
        assert d8253["timing"]["output_freq_hz"] == 1000.0

        calc = calculate_8253_count(clock_hz=1_000_000.0, target_freq_hz=1.0, bcd=False)
        assert calc["needs_cascade"]
        assert calc["cascade_suggestion"]["product"] == 1_000_000

        pic_w = decode_8259_words(icw1=0x13, icw2=0x40, icw4=0x01, ocw1=0xFE)
        assert pic_w["ivt"][0]["ivt_offset_hex"] == "0100h"
        assert pic_w["ivt"][0]["enabled"] is True
        assert pic_w["ivt"][1]["enabled"] is False

    def test_drill_generation_and_grading(self):
        for chip in ("8255", "8253", "8259"):
            drill = generate_drill(chip=chip, direction="encode", seed=42)
            res_ok = grade_drill(drill, drill["expected_hex"])
            assert res_ok["correct"]
            assert res_ok["wrong_bits"] == []

            wrong_byte = (drill["expected_byte"] ^ 0x01) & 0xFF
            res_bad = grade_drill(drill, f"{wrong_byte:02X}h")
            assert not res_bad["correct"]
            assert "D0" in res_bad["wrong_bits"]

        # Verify leading-zero Intel hex starting with 0B (e.g. 0Bh, 0B6h) parses as hex, not binary
        bsr_drill = {"direction": "encode", "expected_byte": 0x0B, "explanation": "BSR Set PC5"}
        assert grade_drill(bsr_drill, "0Bh")["correct"] is True
        pit_drill = {"direction": "encode", "expected_byte": 0xB6, "explanation": "C2 Mode 3"}
        assert grade_drill(pit_drill, "0B6h")["correct"] is True
