import csv
import io

from pipeline import (is_valid_email, merge_records, normalize_email, normalize_name,
                      parse_date, process_row, run_pipeline, main)


def test_normalize_name_and_email():
    assert normalize_name("  john   SMITH ") == "John Smith"
    assert normalize_email(" John.Smith@Acme.COM ") == "john.smith@acme.com"


def test_email_validation():
    assert is_valid_email("a@b.co")
    assert not is_valid_email("sara@@globex.io")
    assert not is_valid_email("tom.hardy@gmail")
    assert not is_valid_email("no spaces@x.com")
    assert not is_valid_email("@x.com")


def test_date_validation():
    assert parse_date("2026-11-01") == "2026-11-01"
    assert parse_date("not-a-date") is None
    assert parse_date("2026-13-40") is None
    assert parse_date("") is None
    assert parse_date(None) is None


def test_reject_reasons():
    assert process_row({"id": "1", "email": "", "updated_at": "2026-01-01"}) == ("rejected", "missing_email")
    assert process_row({"id": "1", "email": "x@@y.com", "updated_at": "2026-01-01"}) == ("rejected", "invalid_email")
    assert process_row({"id": "1", "email": "x@y.com", "updated_at": "nope"}) == ("rejected", "invalid_date")


def test_merge_newest_wins_but_empty_fields_fill_from_older():
    older = {"full_name": "Maria Lopez", "email": "m@u.org", "company": "", "updated_at": "2026-10-01"}
    newer = {"full_name": "", "email": "m@u.org", "company": "Umbrella Corp", "updated_at": "2026-11-05"}
    for order in ([older, newer], [newer, older]):  # input order must not matter
        m = merge_records(order)
        assert m["full_name"] == "Maria Lopez"
        assert m["company"] == "Umbrella Corp"
        assert m["updated_at"] == "2026-11-05"


def test_merge_newer_value_overrides_older():
    older = {"full_name": "Ali Raza", "email": "a@i.co", "company": "Initech", "updated_at": "2026-09-30"}
    newer = {"full_name": "Ali Raza", "email": "a@i.co", "company": "Initech LLC", "updated_at": "2026-12-01"}
    assert merge_records([older, newer])["company"] == "Initech LLC"


def test_malformed_rows_do_not_crash():
    rows = [({"id": "1"}, None), ({"id": "2", "email": None, "updated_at": None}, None),
            ({"id": "3", "email": "a@b.com", "updated_at": "2026-01-01", None: ["extra"]}, None),
            (None, (7, Exception("bad")))]
    clean, rejected = run_pipeline(rows)
    assert len(clean) == 1
    assert [r["id"] for r in rejected] == ["1", "2", "line7"]


def test_end_to_end_with_assessment_file(tmp_path):
    main(["contacts.csv", "--out-dir", str(tmp_path)])
    clean = list(csv.DictReader(open(tmp_path / "clean.csv", encoding="utf-8")))
    rejected = list(csv.DictReader(open(tmp_path / "rejected.csv", encoding="utf-8")))
    assert {r["email"] for r in clean} == {
        "john.smith@acme.com", "ali.raza@initech.co", "maria@umbrella.org"}
    by_email = {r["email"]: r for r in clean}
    assert by_email["john.smith@acme.com"]["company"] == "Acme Inc"      # filled from older row
    assert by_email["maria@umbrella.org"]["full_name"] == "Maria Lopez"  # filled from older row
    assert by_email["ali.raza@initech.co"]["company"] == "Initech LLC"   # newest wins
    assert by_email["ali.raza@initech.co"]["domain"] == "initech.co"
    assert {(r["id"], r["reason"]) for r in rejected} == {
        ("2", "invalid_email"), ("7", "invalid_email"),
        ("9", "invalid_date"), ("10", "missing_email")}
