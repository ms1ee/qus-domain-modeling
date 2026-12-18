"""Shared helpers for reading and writing JSON and CSV files."""
import csv
import json
import os
from datetime import datetime

from config import settings


def ensure_parent_dir(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def default_export_path(name: str, extension: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(settings.FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def load_records(file_path: str) -> list:
    """Load dict records from a JSON or CSV file.

    Raises FileNotFoundError (or other OSError), ValueError (including JSON decode errors).
    """
    if not file_path or not os.path.isfile(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".json":
        with open(file_path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("records", "data", "items", "users", "books"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                data = [data]
        if not isinstance(data, list):
            raise ValueError("JSON content must be a list of records.")
        return [item for item in data if isinstance(item, dict)]
    if extension == ".csv":
        with open(file_path, "r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            return [{(key or "").strip(): value for key, value in row.items()} for row in reader]
    raise ValueError("Unsupported file format. Please provide a .json or .csv file.")


def pick(record: dict, *keys, default=None):
    """Return the first non-empty value among the given keys."""
    for key in keys:
        value = record.get(key)
        if value is None:
            continue
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        return value
    return default


def write_json(path: str, data) -> None:
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def write_csv(path: str, fieldnames: list, rows: list) -> None:
    ensure_parent_dir(path)
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
