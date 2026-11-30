"""Unit tests for 8086 Address Decoding & Chip-Select Lab (74LS138, NAND, OR, 8-bit/Even/Odd)."""

from backend.sim.decoder_lab import (
    build_circuit_spec,
    evaluate_circuit,
    generate_puzzle,
    get_explorer_presets,
    grade_puzzle,
)


def test_even_bank_74ls138_decoding():
    # 8255A at 0300h, 0302h, 0304h, 0306h via 74LS138 Y0#
    spec = build_circuit_spec(
        chip="8255A",
        bus_mode="even",
        topology="74ls138",
        fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 1, 8: 1, 7: 0, 6: 0},
        ls138_output=0,
        select_bits=(5, 4, 3),
    )
    assert [p["hex"] for p in spec["ports"]] == ["0300h", "0302h", "0304h", "0306h"]

    # Port A active when M/IO#=0 and A0=0
    ev_pa = evaluate_circuit(spec, 0x0300, bhe_n=1, mio_n=0)
    assert ev_pa["cs_active"] is True
    assert ev_pa["selected_register"] == "Port A"

    # Control reg at 0306h
    ev_ctrl = evaluate_circuit(spec, 0x0306, bhe_n=1, mio_n=0)
    assert ev_ctrl["cs_active"] is True
    assert ev_ctrl["selected_register"] == "Control Reg"

    # Odd address 0301h must NOT activate Even-bank chip
    ev_odd = evaluate_circuit(spec, 0x0301, bhe_n=0, mio_n=0)
    assert ev_odd["cs_active"] is False

    # Memory cycle (M/IO#=1) must NOT activate I/O chip
    ev_mem = evaluate_circuit(spec, 0x0300, bhe_n=1, mio_n=1)
    assert ev_mem["cs_active"] is False


def test_odd_bank_74ls138_decoding():
    # 8253 on Odd Bank (+2 odd): 0311h, 0313h, 0315h, 0317h via Y2#
    spec = build_circuit_spec(
        chip="8253",
        bus_mode="odd",
        topology="74ls138",
        fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 1, 8: 1, 7: 0, 6: 0},
        ls138_output=2,
        select_bits=(5, 4, 3),
    )
    assert [p["hex"] for p in spec["ports"]] == ["0311h", "0313h", "0315h", "0317h"]

    # Valid odd byte access: A0=1, BHE#=0, M/IO#=0
    ev = evaluate_circuit(spec, 0x0317, bhe_n=0, mio_n=0)
    assert ev["cs_active"] is True
    assert ev["selected_register"] == "Control Word"

    # If BHE#=1, odd bank chip must be deselected
    ev_no_bhe = evaluate_circuit(spec, 0x0317, bhe_n=1, mio_n=0)
    assert ev_no_bhe["cs_active"] is False


def test_8bit_contiguous_or_and_nand_decoders():
    spec_or = build_circuit_spec(
        chip="8255A",
        bus_mode="8bit",
        topology="or",
        fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 1, 8: 0, 7: 0, 6: 1, 5: 0, 4: 0, 3: 0, 2: 0},
    )
    assert [p["hex"] for p in spec_or["ports"]] == ["0240h", "0241h", "0242h", "0243h"]
    assert evaluate_circuit(spec_or, 0x0242, mio_n=0)["selected_register"] == "Port C"
    assert evaluate_circuit(spec_or, 0x0244, mio_n=0)["cs_active"] is False

    spec_nand = build_circuit_spec(
        chip="8259A",
        bus_mode="even",
        topology="nand",
        fixed_bits={15: 0, 14: 0, 13: 0, 12: 0, 11: 0, 10: 0, 9: 0, 8: 0, 7: 0, 6: 0, 5: 1, 4: 0, 3: 0, 2: 0},
    )
    assert [p["hex"] for p in spec_nand["ports"]] == ["0020h", "0022h"]
    assert evaluate_circuit(spec_nand, 0x0022, mio_n=0)["cs_active"] is True
    assert evaluate_circuit(spec_nand, 0x0024, mio_n=0)["cs_active"] is False


def test_partial_decoding_foldback_and_quiz_grader():
    presets = get_explorer_presets()
    partial = [p for p in presets if p["has_foldback"]][0]
    base = partial["base_address"]
    # Flipping don't-care bit A15 still activates CS# (mirror/foldback!)
    assert evaluate_circuit(partial, base, mio_n=0)["cs_active"] is True
    assert evaluate_circuit(partial, base | 0x8000, mio_n=0)["cs_active"] is True

    # Test quiz generation and bit-by-bit grading across all modes
    for mode in ("8bit", "even", "odd"):
        puzzle = generate_puzzle(bus_mode=mode, seed=101)
        perfect_bits = list(puzzle["base_pattern"])
        perfect_ports = [p["hex"] for p in puzzle["ports"]]
        res = grade_puzzle(puzzle, perfect_bits, perfect_ports)
        assert res["passed"] is True
        assert res["score_pct"] == 100.0

        # Flip A8 -> should report A8 wrong
        bad_bits = list(perfect_bits)
        idx_a8 = 15 - 8
        bad_bits[idx_a8] = "0" if bad_bits[idx_a8] == "1" else "1"
        res_bad = grade_puzzle(puzzle, bad_bits, perfect_ports)
        assert res_bad["passed"] is False
        assert "A8" in res_bad["wrong_bits"]
