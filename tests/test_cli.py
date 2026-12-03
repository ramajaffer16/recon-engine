import json

import pytest

from recon_engine.cli import EXIT_EXCEPTIONS, EXIT_INPUT_ERROR, EXIT_OK, main

BANK = "id,reference,amount,date\nB1,REF-1,100.00,2026-03-01\nB2,REF-2,50.00,2026-03-01\n"
SWITCH_MATCHING = "id,rrn,amt,date\nS1,1,100.00,2026-03-01\nS2,2,50.00,2026-03-01\n"
SWITCH_DRIFT = "id,rrn,amt,date\nS1,1,100.00,2026-03-01\nS2,2,50.40,2026-03-02\n"


@pytest.fixture
def files(tmp_path):
    def make(left, right):
        lp, rp = tmp_path / "bank.csv", tmp_path / "switch.csv"
        lp.write_text(left)
        rp.write_text(right)
        return str(lp), str(rp)

    return make


def test_fully_reconciled_exit_code(files, capsys):
    left, right = files(BANK, SWITCH_MATCHING)
    assert main([left, right]) == EXIT_OK
    assert "fully reconciled" in capsys.readouterr().out


def test_exceptions_exit_code_and_csv(files, tmp_path):
    left, right = files(BANK, SWITCH_DRIFT)
    out = tmp_path / "exceptions.csv"
    assert main([left, right, "--exceptions-out", str(out)]) == EXIT_EXCEPTIONS
    assert out.read_text().count("\n") == 3  # header + 2 missing rows


def test_tolerance_flags_resolve_drift(files, capsys):
    left, right = files(BANK, SWITCH_DRIFT)
    code = main([left, right, "--amount-tolerance", "0.5", "--date-window", "1", "--json"])
    assert code == EXIT_OK
    data = json.loads(capsys.readouterr().out)
    assert data["by_match_type"] == {"exact": 1, "fuzzy": 1}


def test_missing_file_is_input_error(tmp_path, capsys):
    assert main([str(tmp_path / "nope.csv"), str(tmp_path / "nope2.csv")]) == EXIT_INPUT_ERROR
    assert "error:" in capsys.readouterr().err


def test_bad_rows_produce_warnings(files, capsys):
    left, right = files(BANK + "B3,REF-3,oops,2026-03-01\n", SWITCH_MATCHING)
    main([left, right])
    assert "warning: left line 4" in capsys.readouterr().err


def test_negative_tolerance_rejected(files):
    left, right = files(BANK, SWITCH_MATCHING)
    with pytest.raises(SystemExit):
        main([left, right, "--amount-tolerance", "-1"])
