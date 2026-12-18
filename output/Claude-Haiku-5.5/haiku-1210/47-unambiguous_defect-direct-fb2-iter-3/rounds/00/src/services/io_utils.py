"""JSON/CSV file helpers shared by the import and export services."""
import csv
import json
import os

SUPPORTED_FORMATS = ("json", "csv")


def detect_format(path):
    """Return 'json' or 'csv' based on the file extension, or None if unsupported."""
    extension = os.path.splitext(str(path))[1].lower().lstrip(".")
    return extension if extension in SUPPORTED_FORMATS else None


def read_records(path):
    """Read a JSON or CSV file and return a list of dict records.

    Raises OSError, ValueError (includes JSON/Unicode errors) or csv.Error on failure.
    """
    fmt = detect_format(path)
    if fmt is None:
        raise ValueError("Unsupported file type. Use a .json or .csv file.")
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        if fmt == "csv":
            return [dict(row) for row in csv.DictReader(handle)]
        data = json.load(handle)
    if isinstance(data, dict):
        for key in ("users", "books", "records", "data", "items"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        raise ValueError("JSON file must contain a list of records.")
    return [item for item in data if isinstance(item, dict)]


def write_records(path, records, fieldnames, fmt):
    """Write records as CSV (with header) or JSON. Returns the number of records written."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        if fmt == "csv":
            writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)
        else:
            json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
    return len(records)


def pick_field(record, *names):
    """Return the first non-empty value among the given (case-insensitive) keys, as text."""
    lowered = {str(key).strip().lower(): value for key, value in record.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def summarize_import(kind, added, errors):
    """Build a human-readable import summary."""
    lines = [f"Imported {added} {kind}; {len(errors)} record(s) skipped."]
    lines.extend(f"  - {error}" for error in errors[:10])
    if len(errors) > 10:
        lines.append(f"  ... and {len(errors) - 10} more")
    return "\n".join(lines)
