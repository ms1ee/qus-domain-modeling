"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service, _clean
from utils.logger import get_session_user, log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


class DataIOService:
    def default_export_path(self, kind, fmt):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{fmt}")

    def _export(self, records, path, fmt, fields):
        fmt = (fmt or "").lower()
        if fmt not in ("json", "csv"):
            return False, "Unsupported format. Use json or csv."
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            if fmt == "json":
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(records, fh, ensure_ascii=False, indent=2, default=str)
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                    writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(records)
        except PermissionError:
            log_error("data_export", f"Permission denied: {path}")
            return False, "Permission denied while writing the file."
        except OSError as exc:
            log_error("data_export", f"{path}: {exc}")
            return False, f"Export failed: {exc}"
        log_operation("data_export", get_session_user(), f"Exported {len(records)} records to {path}")
        return True, f"Exported {len(records)} records to {path}."

    def export_users(self, path, fmt="csv"):
        return self._export(user_service.get_all_users(), path, fmt, USER_EXPORT_FIELDS)

    def export_books(self, path, fmt="json"):
        return self._export(book_service.get_all_books(), path, fmt, BOOK_EXPORT_FIELDS)

    def read_records(self, path):
        """Read records from a .json or .csv file. Returns (records, error_message)."""
        ext = os.path.splitext(path or "")[1].lower()
        try:
            if ext == ".json":
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    for key in ("users", "books", "records"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                return data, ""
            if ext == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as fh:
                    return list(csv.DictReader(fh)), ""
            return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            log_error("data_import", f"{path}: {exc}")
            return None, f"The file content is invalid: {exc}"
        except OSError as exc:
            log_error("data_import", f"{path}: {exc}")
            return None, f"File error: {exc}"

    def import_users(self, path):
        records, err = self.read_records(path)
        if records is None:
            return False, err
        added, skipped, problems = 0, 0, []
        for index, rec in enumerate(records, start=1):
            if not isinstance(rec, dict):
                skipped += 1
                continue
            ok, msg = user_service.import_user(
                _clean(rec.get("StudentId")),
                _clean(rec.get("Name")),
                rec.get("Password"),
                _clean(rec.get("tel")) or None,
                rec.get("IsAdmin", 0),
            )
            if ok:
                added += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {msg}")
        summary = f"Imported {added} users, skipped {skipped}."
        if problems:
            summary += " Examples: " + "; ".join(problems[:3])
        log_operation("data_import", get_session_user(), f"Imported users from {path}: {summary}")
        return True, summary

    def import_books(self, path):
        records, err = self.read_records(path)
        if records is None:
            return False, err
        added, skipped, problems = 0, 0, []
        for index, rec in enumerate(records, start=1):
            if not isinstance(rec, dict):
                skipped += 1
                continue
            ok, msg = book_service.add_book(
                _clean(rec.get("BookName")),
                _clean(rec.get("BookId")),
                _clean(rec.get("Auth")),
                _clean(rec.get("Category")) or None,
                _clean(rec.get("Publisher")) or None,
                _clean(rec.get("PublishTime")) or None,
                _clean(rec.get("NumStorage")) or "0",
            )
            if ok:
                added += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {msg}")
        summary = f"Imported {added} books, skipped {skipped}."
        if problems:
            summary += " Examples: " + "; ".join(problems[:3])
        log_operation("data_import", get_session_user(), f"Imported books from {path}: {summary}")
        return True, summary


data_io_service = DataIOService()
