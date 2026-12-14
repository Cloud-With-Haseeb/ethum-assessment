import csv
import os
from pipeline import (clean_name, clean_email, is_valid_email, fix_date,
                      check_row, merge_two, run)

HERE = os.path.dirname(__file__)


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_names_and_emails_are_cleaned():
    assert clean_name("  john   SMITH ") == "John Smith"
    assert clean_email(" John.Smith@Acme.COM ") == "john.smith@acme.com"


def test_email_validation():
    assert is_valid_email("a@b.co")
    assert not is_valid_email("sara@@globex.io")
    assert not is_valid_email("tom.hardy@gmail")
    assert not is_valid_email("@x.com")
    assert not is_valid_email("a b@x.com")


def test_date_validation():
    assert fix_date("2026-11-01") == "2026-11-01"
    assert fix_date("not-a-date") is None
    assert fix_date("2026-13-40") is None
    assert fix_date("") is None


def test_reject_reasons():
    assert check_row({"email": "", "updated_at": "2026-01-01"})[1] == "missing_email"
    assert check_row({"email": "x@@y.com", "updated_at": "2026-01-01"})[1] == "invalid_email"
    assert check_row({"email": "x@y.com", "updated_at": "nope"})[1] == "invalid_date"


def test_merge_empty_new_field_is_filled_from_old():
    old = {"full_name": "Maria Lopez", "email": "m@u.org", "company": "", "updated_at": "2026-10-01"}
    new = {"full_name": "", "email": "m@u.org", "company": "Umbrella Corp", "updated_at": "2026-11-05"}
    merged = merge_two(old, new)
    assert merged["full_name"] == "Maria Lopez"
    assert merged["company"] == "Umbrella Corp"
    assert merged["updated_at"] == "2026-11-05"
    # the order of the two rows must not matter
    assert merge_two(new, old) == merged


def test_merge_newer_value_wins():
    old = {"full_name": "Ali Raza", "email": "a@i.co", "company": "Initech", "updated_at": "2026-09-30"}
    new = {"full_name": "Ali Raza", "email": "a@i.co", "company": "Initech LLC", "updated_at": "2026-12-01"}
    assert merge_two(old, new)["company"] == "Initech LLC"


def test_full_run_on_assessment_file(tmp_path):
    run(os.path.join(HERE, "contacts.csv"), str(tmp_path))
    clean = read_csv(tmp_path / "clean.csv")
    rejected = read_csv(tmp_path / "rejected.csv")

    by_email = {}
    for row in clean:
        by_email[row["email"]] = row
    assert set(by_email) == {"john.smith@acme.com", "ali.raza@initech.co", "maria@umbrella.org"}
    assert by_email["john.smith@acme.com"]["company"] == "Acme Inc"
    assert by_email["maria@umbrella.org"]["full_name"] == "Maria Lopez"
    assert by_email["ali.raza@initech.co"]["company"] == "Initech LLC"
    assert by_email["ali.raza@initech.co"]["domain"] == "initech.co"

    reasons = {}
    for row in rejected:
        reasons[row["id"]] = row["reason"]
    assert reasons == {"2": "invalid_email", "7": "invalid_email",
                       "9": "invalid_date", "10": "missing_email"}


def test_broken_rows_do_not_crash(tmp_path):
    bad_file = tmp_path / "bad.csv"
    # row 11 is too short, row 12 has too many columns, row 13 is fine
    bad_file.write_text("id,full_name,email,company,updated_at\n"
                        "11,Short Row\n"
                        "12,A,a@b.com,C,2026-01-01,extra,columns\n"
                        "13,Bob,bob@b.com,C,2026-01-01\n", encoding="utf-8")
    run(str(bad_file), str(tmp_path))
    assert len(read_csv(tmp_path / "clean.csv")) == 2
    assert read_csv(tmp_path / "rejected.csv")[0]["id"] == "11"