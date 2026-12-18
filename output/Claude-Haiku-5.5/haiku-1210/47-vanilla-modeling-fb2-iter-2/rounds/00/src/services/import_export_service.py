"""Batch import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
import re
from dataclasses import asdict, fields

from models.entities import Book
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_operation

HASH_RE = re.compile(r"[0-9a-fA-F]{32}")
USER_FIELDS = ["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"]


def _pick(record, *keys):
    for key in keys:
        if key in record and record[key] is not None:
            return str(record[key]).strip()
    return ""


class ImportExportService:
    # ----- export -----------------------------------------------------------
    def _write(self, path, fmt, rows, field_names):
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if fmt == "json":
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(rows, fh, ensure_ascii=False, indent=2)
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                    writer = csv.DictWriter(fh, fieldnames=field_names, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
        except PermissionError:
            return False, f"Permission denied while writing {path}."
        except FileNotFoundError:
            return False, f"Directory not found for {path}."
        except OSError as exc:
            return False, f"Cannot write file: {exc}"
        log_operation("EXPORT", auth_service.actor_id(), f"{len(rows)} record(s) -> {path}")
        return True, f"Exported {len(rows)} record(s) to {path}."

    def _user_rows(self):
        return [{"StudentId": u.studentId, "Name": u.name, "IsAdmin": u.isAdmin,
                 "Tel": u.tel or "", "CreateTime": u.createTime or ""}
                for u in user_service.get_all_users()]

    def export_users_csv(self, path):
        """Export users (passwords are excluded). Returns (success, message)."""
        return self._write(path, "csv", self._user_rows(), USER_FIELDS)

    def export_users_json(self, path):
        return self._write(path, "json", self._user_rows(), USER_FIELDS)

    def _book_rows(self):
        return [asdict(b) for b in book_service.get_all_books()]

    def export_books_json(self, path):
        return self._write(path, "json", self._book_rows(), [f.name for f in fields(Book)])

    def export_books_csv(self, path):
        return self._write(path, "csv", self._book_rows(), [f.name for f in fields(Book)])

    # ----- import -----------------------------------------------------------
    def _read_records(self, path, collection):
        """Return (records, error). Supports .json (list or {collection: [...]}) and .csv."""
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    data = data.get(collection, [])
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
            elif ext == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as fh:
                    data = list(csv.DictReader(fh))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied while reading {path}."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON: {exc}"
        except UnicodeDecodeError:
            return None, "The file must be UTF-8 encoded."
        except csv.Error as exc:
            return None, f"Invalid CSV: {exc}"
        except OSError as exc:
            return None, f"Cannot read file: {exc}"
        records = [r for r in data if isinstance(r, dict)]
        if not records:
            return None, "No valid records were found in the file."
        return records, None

    @staticmethod
    def _summary(kind, added, failures):
        lines = [f"Imported {added} {kind}; {len(failures)} record(s) rejected."]
        for item in failures[:10]:
            lines.append(f"  - {item}")
        if len(failures) > 10:
            lines.append(f"  ... and {len(failures) - 10} more.")
        return "\n".join(lines)

    def import_books(self, path):
        records, err = self._read_records(path, "books")
        if err:
            return False, err
        added, failures = 0, []
        for idx, rec in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                book_name=_pick(rec, "BookName", "bookName", "title"),
                book_id=_pick(rec, "BookId", "bookId"),
                auth=_pick(rec, "Auth", "author"),
                category=_pick(rec, "Category", "category") or None,
                publisher=_pick(rec, "Publisher", "publisher") or None,
                publish_time=_pick(rec, "PublishTime", "publishTime") or None,
                num_storage=_pick(rec, "NumStorage", "numStorage") or 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {idx}: {msg}")
        log_operation("IMPORT_BOOKS", auth_service.actor_id(), f"file={path} added={added}")
        return True, self._summary("book(s)", added, failures)

    def import_users(self, path):
        records, err = self._read_records(path, "users")
        if err:
            return False, err
        added, failures = 0, []
        for idx, rec in enumerate(records, start=1):
            password = _pick(rec, "Password", "password")
            admin_raw = _pick(rec, "IsAdmin", "isAdmin").lower()
            is_admin = 1 if admin_raw in ("1", "true", "yes", "y") else 0
            ok, msg = user_service.add_user(
                _pick(rec, "StudentId", "studentId"),
                _pick(rec, "Name", "name"),
                password,
                _pick(rec, "Tel", "tel") or None,
                is_admin,
                password_is_hash=bool(HASH_RE.fullmatch(password)),
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {idx}: {msg}")
        log_operation("IMPORT_USERS", auth_service.actor_id(), f"file={path} added={added}")
        return True, self._summary("user(s)", added, failures)


import_export_service = ImportExportService()
