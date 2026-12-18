"""Helpers for reading and writing JSON and CSV data files."""

import csv
import json
import os

ALIASES = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "isadmin": "is_admin",
    "admin": "is_admin",
    "tel": "tel",
    "contact": "tel",
    "phone": "tel",
    "bookname": "book_name",
    "title": "book_name",
    "bookid": "book_id",
    "isbn": "book_id",
    "auth": "author",
    "author": "author",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "publishdate": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
    "quantity": "num_storage",
}


def normalize_key(key) -> str:
    return str(key).strip().lower().replace("_", "").replace(" ", "").replace("-", "")


def normalize_record(record: dict) -> dict:
    """Map a raw record (any key style) onto the canonical snake_case field names."""
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        norm = normalize_key(key)
        target = ALIASES.get(norm, norm)
        if isinstance(value, str):
            value = value.strip()
        result[target] = value
    return result


def load_records(file_path: str) -> list[dict]:
    """Load records from a JSON or CSV file. Raises OSError or ValueError on failure."""
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".json":
        with open(file_path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            lists = [value for value in data.values() if isinstance(value, list)]
            if not lists:
                raise ValueError("JSON object does not contain a list of records.")
            data = lists[0]
        if not isinstance(data, list):
            raise ValueError("JSON root must be a list of records.")
        records = data
    elif extension == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            records = list(csv.DictReader(handle))
    else:
        raise ValueError("Unsupported file type. Use a .json or .csv file.")
    return [normalize_record(record) for record in records if isinstance(record, dict)]


def write_json(file_path: str, records: list[dict]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as handle:
        json.dump(records, handle, ensure_ascii=False, indent=2)


def write_csv(file_path: str, rows: list[dict], fieldnames: list[str]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
    with open(file_path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
