"""JSON and CSV file helpers with defensive error handling."""
import csv
import json
import os


def _describe_os_error(exc, path):
    if isinstance(exc, FileNotFoundError):
        return f"File or directory not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {path}"
    return f"File operation failed: {exc}"


def _ensure_parent(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def read_records(path):
    """Read a JSON or CSV file of records.

    Returns (records, error_message). records is None when reading failed.
    """
    if not path:
        return None, "No file path was given."
    try:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
            if not isinstance(data, list):
                return None, "The JSON file must contain a list of records."
            return [item for item in data if isinstance(item, dict)], ""
        if ext == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                records = [{k: v for k, v in row.items() if k} for row in reader]
            return records, ""
        return None, "Unsupported file type. Use a .json or .csv file."
    except FileNotFoundError:
        return None, f"File not found: {path}"
    except PermissionError:
        return None, f"Permission denied when reading: {path}"
    except (OSError, ValueError) as exc:
        return None, f"Could not read the file: {exc}"


def write_csv(path, rows, fields):
    """Write rows to CSV. Returns (success, message)."""
    try:
        _ensure_parent(path)
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({field: row.get(field, "") for field in fields})
        return True, f"Exported {len(rows)} record(s) to {path}."
    except (OSError, ValueError) as exc:
        return False, _describe_os_error(exc, path)


def write_json(path, data):
    """Write data to JSON. Returns (success, message)."""
    try:
        _ensure_parent(path)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, default=str)
        return True, f"Exported {len(data)} record(s) to {path}."
    except (OSError, ValueError) as exc:
        return False, _describe_os_error(exc, path)
