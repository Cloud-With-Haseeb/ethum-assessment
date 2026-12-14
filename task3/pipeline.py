
"""Task 3: Messy contact data pipeline.

Usage: python pipeline.py contacts.csv [--out-dir DIR]
Writes clean.csv and rejected.csv.

Design: stream the input row by row; every row is validated inside its own try/except
so a bad row is rejected instead of crashing the run. Valid rows are merged by email:
older rows are applied first, newer rows overwrite field by field, but an EMPTY field
in a newer row never overwrites an existing value.
"""
import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")  # exactly one @, dot in domain, no spaces
CLEAN_COLUMNS = ["full_name", "email", "domain", "company", "updated_at"]
MERGE_FIELDS = ["full_name", "company", "updated_at"]


# ---------- normalization / validation ----------
def clean_text(value):
    """Trim and collapse inner whitespace. None -> ''."""
    return " ".join((value or "").split())


def normalize_name(value):
    return clean_text(value).title()


def normalize_email(value):
    return clean_text(value).lower()


def is_valid_email(email):
    return bool(EMAIL_RE.match(email))


def parse_date(value):
    """Return a normalised YYYY-MM-DD string, or None if invalid."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def process_row(raw):
    """Return ('ok', record) or ('rejected', reason)."""
    email = normalize_email(raw.get("email"))
    if not email:
        return "rejected", "missing_email"
    if not is_valid_email(email):
        return "rejected", "invalid_email"

    date = parse_date(clean_text(raw.get("updated_at")))
    if date is None:
        return "rejected", "invalid_date"

    return "ok", {
        "full_name": normalize_name(raw.get("full_name")),
        "email": email,
        "company": clean_text(raw.get("company")),
        "updated_at": date,
    }


# ---------- merge ----------
def merge_records(records):
    """Newest wins; empty newer fields retain older values.
    Ties on date: later row in the file wins (stable sort).
    """
    merged = {}

    for rec in sorted(records, key=lambda r: r["updated_at"]):
        for field in MERGE_FIELDS:
            if rec[field]:
                merged[field] = rec[field]
            else:
                merged.setdefault(field, "")

        merged["email"] = rec["email"]

    return merged


def build_clean_row(merged):
    return {
        "full_name": merged["full_name"],
        "email": merged["email"],
        "domain": merged["email"].split("@", 1)[1],
        "company": merged["company"],
        "updated_at": merged["updated_at"],
    }


# ---------- orchestration ----------
def iter_rows(reader):
    """Yield (row, error). A csv.Error on one line must not stop the run."""
    while True:
        try:
            yield next(reader), None
        except StopIteration:
            return
        except csv.Error as exc:
            yield None, (reader.line_num, exc)


def run_pipeline(rows):
    """rows: iterable of (row_dict_or_None, error_or_None).
    Returns (clean, rejected).
    """
    by_email = {}
    rejected = []

    for raw, err in rows:
        if err is not None:
            rejected.append({"id": f"line{err[0]}", "reason": "invalid_email"})
            continue

        row_id = clean_text(raw.get("id")) if isinstance(raw, dict) else ""

        try:
            status, result = process_row(raw)
        except Exception:
            status, result = "rejected", "invalid_email"

        if status == "ok":
            by_email.setdefault(result["email"], []).append(result)
        else:
            rejected.append({"id": row_id, "reason": result})

    clean = [
        build_clean_row(merge_records(records))
        for records in by_email.values()
    ]

    return clean, rejected


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


# ---------- entry point ----------
def main(argv=None):
    ap = argparse.ArgumentParser(description="Clean a messy contacts CSV.")
    ap.add_argument("input")
    ap.add_argument("--out-dir", default=".")
    args = ap.parse_args(argv)

    # Resolve relative input paths from the current directory first.
    # If not found, resolve them relative to this script's directory.
    input_path = Path(args.input)

    if not input_path.is_absolute() and not input_path.exists():
        input_path = Path(__file__).resolve().parent / input_path

    with open(input_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        if reader.fieldnames:
            reader.fieldnames = [
                clean_text(header).lower()
                for header in reader.fieldnames
            ]

        clean, rejected = run_pipeline(iter_rows(reader))

    os.makedirs(args.out_dir, exist_ok=True)

    write_csv(
        os.path.join(args.out_dir, "clean.csv"),
        CLEAN_COLUMNS,
        clean,
    )

    write_csv(
        os.path.join(args.out_dir, "rejected.csv"),
        ["id", "reason"],
        rejected,
    )

    print(
        f"clean: {len(clean)}  rejected: {len(rejected)}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
