"""Safe JSON/CSV reading and writing. Failures return None/False and never crash."""
import csv
import json
import os

from utils.logger import log_error


def _report(operation, path, exc):
    if isinstance(exc, FileNotFoundError):
        reason = "file not found"
    elif isinstance(exc, PermissionError):
        reason = "permission denied"
    elif isinstance(exc, json.JSONDecodeError):
        reason = "invalid JSON content"
    elif isinstance(exc, UnicodeDecodeError):
        reason = "file is not valid UTF-8 text"
    elif isinstance(exc, csv.Error):
        reason = "invalid CSV content"
    else:
        reason = "file system error"
    print(f"Error: {reason}: {path}")
    log_error(operation, f"{reason}: {path} ({exc.__class__.__name__})")


def pick_field(record, *names):
    """Return the first matching field (case-insensitive) as a stripped string, or ''."""
    lowered = {str(k).lower(): v for k, v in record.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None:
            return str(value).strip()
    return ""


def read_records(path):
    """Read a .json or .csv file into a list of dict records. Returns None on failure."""
    ext = os.path.splitext(str(path))[1].lower()
    if ext == ".json":
        return _read_json(path)
    if ext == ".csv":
        return _read_csv(path)
    print("Error: unsupported file type. Use .json or .csv.")
    log_error("read_records", f"unsupported file type: {path}")
    return None


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        _report("read_json", path, exc)
        return None
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list):
                data = value
                break
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        print(f"Error: JSON must contain a list of objects: {path}")
        log_error("read_json", f"unexpected structure: {path}")
        return None
    return data


def _read_csv(path):
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    except (OSError, ValueError, csv.Error) as exc:
        _report("read_csv", path, exc)
        return None


def write_records(path, fieldnames, records):
    """Write records to .json or .csv (chosen by extension). Returns True on success."""
    ext = os.path.splitext(str(path))[1].lower()
    if ext not in (".json", ".csv"):
        print("Error: unsupported file type. Use .json or .csv.")
        return False
    cleaned = [{key: record.get(key) for key in fieldnames} for record in records]
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if ext == ".json":
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(cleaned, handle, ensure_ascii=False, indent=2, default=str)
        else:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(cleaned)
        return True
    except (OSError, ValueError, csv.Error) as exc:
        _report("write_records", path, exc)
        return False
