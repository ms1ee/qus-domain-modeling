"""File import/export helpers for JSON and CSV data. Failures return None or False."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from utils.logger import log_error


def default_export_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def load_records(file_path):
    """Load records from a JSON or CSV file.

    Returns (records, message). records is None when the file cannot be used.
    """
    if not file_path:
        return None, "No file path was provided."
    extension = os.path.splitext(file_path)[1].lower()
    if extension not in (".json", ".csv"):
        return None, "Unsupported file type. Please use a .json or .csv file."
    try:
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            else:
                reader = csv.DictReader(handle)
                records = []
                for row in reader:
                    cleaned = {}
                    for key, value in row.items():
                        clean_key = (key or "").strip()
                        cleaned[clean_key] = value.strip() if isinstance(value, str) else value
                    records.append(cleaned)
    except FileNotFoundError:
        log_error("load_records", f"file not found: {file_path}")
        return None, f"File not found: {file_path}"
    except PermissionError:
        log_error("load_records", f"permission denied: {file_path}")
        return None, f"Permission denied when reading: {file_path}"
    except json.JSONDecodeError:
        log_error("load_records", f"malformed JSON: {file_path}")
        return None, "The JSON file is malformed and could not be parsed."
    except (csv.Error, UnicodeDecodeError):
        log_error("load_records", f"unparsable content: {file_path}")
        return None, "The file content could not be parsed."
    except OSError as exc:
        log_error("load_records", str(exc))
        return None, f"File error: {exc.strerror or exc}"

    if not records:
        return None, "The file contains no valid records."
    return records, f"Loaded {len(records)} record(s)."


def write_json(records, file_path):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as handle:
            json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
        return True
    except (OSError, TypeError, ValueError) as exc:
        log_error("write_json", str(exc))
        return False


def write_csv(records, fieldnames, file_path):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
        with open(file_path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)
        return True
    except (OSError, csv.Error, ValueError) as exc:
        log_error("write_csv", str(exc))
        return False
