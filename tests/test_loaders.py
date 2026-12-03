import json
from datetime import date
from decimal import Decimal

import pytest

from recon_engine.loaders import SchemaError, load_csv, load_file, load_json, resolve_columns


def write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_load_csv_with_aliases_and_bad_rows(tmp_path):
    path = write(
        tmp_path,
        "bank.csv",
        "ID,Ref,Amount,Value_Date,Narration\n"
        "B1,REF-001,\"1,500.00\",2026-03-01,Till payment\n"
        "B2,REF-002,abc,2026-03-01,Broken amount\n"
        "B3,REF-003,200,not-a-date,Broken date\n"
        ",REF-004,10,2026-03-01,Missing id\n"
        "B5,,75.5,02/03/2026,No reference\n",
    )
    result = load_csv(path)

    assert [t.txn_id for t in result.transactions] == ["B1", "B5"]
    first = result.transactions[0]
    assert first.reference == "1"
    assert first.amount == Decimal("1500.00")
    assert first.txn_date == date(2026, 3, 1)
    assert first.source == "bank"
    assert first.description == "Till payment"
    assert result.transactions[1].reference == ""
    assert [e.line for e in result.errors] == [3, 4, 5]


def test_load_csv_missing_required_column(tmp_path):
    path = write(tmp_path, "bad.csv", "id,reference,date\nX,1,2026-01-01\n")
    with pytest.raises(SchemaError, match="amount"):
        load_csv(path)


def test_load_json_list_and_wrapped(tmp_path):
    records = [{"id": "S1", "rrn": "TXN9", "amt": 10, "date": "2026-03-01"}]
    plain = write(tmp_path, "switch.json", json.dumps(records))
    wrapped = write(tmp_path, "wrapped.json", json.dumps({"transactions": records}))

    for path in (plain, wrapped):
        result = load_json(path, source="switch")
        assert len(result.transactions) == 1
        assert result.transactions[0].reference == "9"
        assert result.transactions[0].source == "switch"


def test_load_json_rejects_non_list(tmp_path):
    path = write(tmp_path, "bad.json", json.dumps({"foo": 1}))
    with pytest.raises(SchemaError):
        load_json(path)


def test_load_file_dispatches_on_extension(tmp_path):
    path = write(tmp_path, "data.txt", "id,amount,date\n")
    with pytest.raises(SchemaError, match="unsupported"):
        load_file(path)


def test_resolve_columns_is_case_insensitive():
    mapping = resolve_columns(["TRANSACTION_ID", "Amt", "Posting_Date"])
    assert mapping == {"txn_id": "TRANSACTION_ID", "amount": "Amt", "txn_date": "Posting_Date"}
