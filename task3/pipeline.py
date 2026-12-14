# Task 3: Messy Contact Data Pipeline
# Usage:  python pipeline.py contacts.csv
#
# Approach: read the file one row at a time. For each row:
#   1. clean it (trim spaces, lowercase the email, Title Case the name)
#   2. validate it; invalid rows go to rejected.csv with a reason
#   3. valid rows are stored in a dictionary keyed by email;
#      if the email is already stored, the two rows are merged

import csv
import sys
from datetime import datetime


# ---------- cleaning ----------
def clean_spaces(text):
    if text is None:                  # a missing value becomes an empty string
        return ""
    return " ".join(text.split())     # removes extra spaces at the start, end and middle


def clean_name(text):
    return clean_spaces(text).title()     # "john SMITH" -> "John Smith"


def clean_email(text):
    return clean_spaces(text).lower()


# ---------- validation ----------
def is_valid_email(email):
    if " " in email:
        return False
    if email.count("@") != 1:         # "sara@@globex.io" has two @ signs
        return False
    name, domain = email.split("@")
    if name == "":
        return False
    if "." not in domain:             # "tom.hardy@gmail" has no dot in the domain
        return False
    if domain.startswith(".") or domain.endswith("."):
        return False
    return True


def fix_date(text):
    # returns the date as YYYY-MM-DD, or None if it is not a real date
    try:
        date = datetime.strptime(text, "%Y-%m-%d")
        return date.strftime("%Y-%m-%d")
    except ValueError:
        return None


def check_row(row):
    # returns (clean_row, None) for a valid row, or (None, reason) for an invalid one
    email = clean_email(row.get("email"))
    if email == "":
        return None, "missing_email"
    if not is_valid_email(email):
        return None, "invalid_email"

    date = fix_date(clean_spaces(row.get("updated_at")))
    if date is None:
        return None, "invalid_date"

    clean_row = {
        "full_name": clean_name(row.get("full_name")),
        "email": email,
        "company": clean_spaces(row.get("company")),
        "updated_at": date,
    }
    return clean_row, None


# ---------- merging two rows that have the same email ----------
def merge_two(old_row, new_row):
    # the row with the more recent date is "newer"
    # (if the dates are equal, the row that came later in the file wins)
    if new_row["updated_at"] >= old_row["updated_at"]:
        newer = new_row
        older = old_row
    else:
        newer = old_row
        older = new_row

    merged = {"email": newer["email"], "updated_at": newer["updated_at"]}
    for field in ["full_name", "company"]:
        if newer[field] != "":
            merged[field] = newer[field]      # the newer value wins
        else:
            merged[field] = older[field]      # newer is empty: fill from the older row
    return merged


# ---------- the whole job ----------
def run(input_file, output_folder="."):
    people = {}      # maps email to the merged row for that email
    rejected = []    # list of {"id": ..., "reason": ...}

    with open(input_file, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        # clean the column names too (e.g. " Email " becomes "email")
        if reader.fieldnames is not None:
            reader.fieldnames = [clean_spaces(name).lower() for name in reader.fieldnames]

        for row in reader:
            row_id = clean_spaces(row.get("id"))
            try:
                clean_row, reason = check_row(row)
            except Exception:
                # a badly broken row must never crash the program
                rejected.append({"id": row_id, "reason": "invalid_email"})
                continue

            if reason is not None:
                rejected.append({"id": row_id, "reason": reason})
                continue

            email = clean_row["email"]
            if email in people:
                people[email] = merge_two(people[email], clean_row)
            else:
                people[email] = clean_row

    # write clean.csv
    with open(output_folder + "/clean.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["full_name", "email", "domain", "company", "updated_at"])
        for person in people.values():
            domain = person["email"].split("@")[1]
            writer.writerow([person["full_name"], person["email"], domain,
                             person["company"], person["updated_at"]])

    # write rejected.csv
    with open(output_folder + "/rejected.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "reason"])
        for item in rejected:
            writer.writerow([item["id"], item["reason"]])

    print("clean rows:", len(people), " rejected rows:", len(rejected))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python pipeline.py contacts.csv")
    else:
        run(sys.argv[1])