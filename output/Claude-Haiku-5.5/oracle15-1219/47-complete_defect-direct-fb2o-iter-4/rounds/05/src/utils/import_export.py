"""File reading and writing for JSON and CSV data exchange."""
import csv
import json
import os

SUPPORTED_EXTENSIONS = (".json", ".csv")


def normalize_record(record):
    """Lower-case keys and drop underscores/spaces so 'StudentId', 'student_id' and 'studentid' match."""
    normalized = {}
    for key, value in record.items():
        if key is None:
            continue
        cleaned = str(key).strip().lower().replace("_", "").replace(" ", "")
        normalized[cleaned] = value
    return normalized


def pick(record, *names):
    """Return the first non-empty value (as stripped text) among the normalized names."""
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class FileExchange:
    def read_records(self, path):
        """Read a JSON array (or object containing a list) or a CSV file. Returns list[dict] or None."""
        extension = os.path.splitext(str(path))[1].lower()
        if extension not in SUPPORTED_EXTENSIONS:
            print(f"Unsupported file type '{extension or 'none'}'. Use a .json or .csv file.")
            return None
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("records", "data", "users", "books"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        data = [data]
                if not isinstance(data, list):
                    raise ValueError("JSON root must be a list of objects")
                return [item for item in data if isinstance(item, dict)]
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return [dict(row) for row in csv.DictReader(handle)]
        except FileNotFoundError:
            print(f"File not found: {path}")
        except PermissionError:
            print(f"Permission denied when reading: {path}")
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            print(f"Could not parse the file: {exc}")
        except OSError as exc:
            print(f"File error: {exc}")
        return None

    def write_records(self, path, records, fieldnames=None):
        """Write records as JSON (default) or CSV (.csv extension). Returns True on success."""
        extension = os.path.splitext(str(path))[1].lower()
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if extension == ".csv":
                names = fieldnames or (list(records[0].keys()) if records else [])
                with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=names, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(records)
            else:
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
            return True
        except PermissionError:
            print(f"Permission denied when writing: {path}")
        except (OSError, csv.Error, TypeError, ValueError) as exc:
            print(f"Could not write the file: {exc}")
        return False


file_exchange = FileExchange()
