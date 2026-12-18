"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os

from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel"]
BOOK_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]


def _field(record, *names):
    for name in names:
        if name in record and record[name] is not None:
            return str(record[name]).strip()
    return ""


class ImportExportService:
    # ----- export ----------------------------------------------------------
    def export_users(self, path):
        rows = [{f: u.get(f) for f in USER_FIELDS} for u in user_service.get_all_users()]
        return self._write(path, USER_FIELDS, rows, "user")

    def export_books(self, path):
        rows = [{f: b.get(f) for f in BOOK_FIELDS} for b in book_service.get_all_books()]
        return self._write(path, BOOK_FIELDS, rows, "book")

    def _write(self, path, fields, rows, label):
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            ext = os.path.splitext(path)[1].lower()
            if ext == ".json":
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(rows, fh, ensure_ascii=False, indent=2)
            elif ext == ".csv":
                with open(path, "w", newline="", encoding="utf-8") as fh:
                    writer = csv.DictWriter(fh, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(rows)
            else:
                return False, "Unsupported file format. Use .json or .csv."
        except PermissionError:
            return False, "Permission denied while writing the file."
        except OSError as exc:
            return False, f"Could not write the file: {exc}"
        log_operation("export", "admin", f"Exported {len(rows)} {label} record(s) to {path}")
        return True, f"Exported {len(rows)} {label} record(s) to {path}."

    # ----- import ----------------------------------------------------------
    @staticmethod
    def _read_records(path):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                data = next((v for v in data.values() if isinstance(v, list)), None)
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return data
        if ext == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as fh:
                return list(csv.DictReader(fh))
        raise ValueError("Unsupported file format. Use .json or .csv.")

    def _read_or_error(self, path):
        try:
            return self._read_records(path), None
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            return None, f"Could not read the file: {exc}"

    def import_users(self, path):
        records, error = self._read_or_error(path)
        if error:
            return False, error
        added, skipped, invalid = 0, 0, []
        for index, record in enumerate(records, 1):
            if not isinstance(record, dict):
                invalid.append(f"record {index}: not an object")
                continue
            status, message = self._import_user(record)
            if status == "added":
                added += 1
            elif status == "skipped":
                skipped += 1
            else:
                invalid.append(f"record {index}: {message}")
        log_operation("import_users", "admin", f"Imported from {path}: {added} added")
        return True, self._summary("user", added, skipped, invalid)

    def _import_user(self, record):
        sid = _field(record, "StudentId", "student_id")
        name = _field(record, "Name", "name")
        raw_password = _field(record, "Password", "password")
        tel = _field(record, "tel", "Tel", "contact") or None
        admin_raw = _field(record, "IsAdmin", "is_admin").lower()

        ok, err = validator.validate_student_id(sid)
        if not ok:
            return "invalid", err
        ok, err = validator.validate_name(name)
        if not ok:
            return "invalid", err
        ok, err = validator.validate_tel(tel, required=False)
        if not ok:
            return "invalid", err
        if validator.HASH_PATTERN.match(raw_password):
            hashed = raw_password.lower()
        else:
            ok, err = validator.validate_password(raw_password)
            if not ok:
                return "invalid", err
            hashed = encryptor.md5_hash(raw_password)
        if user_service.get_user_by_id(sid) is not None:
            return "skipped", "already exists"
        is_admin = 1 if admin_raw in ("1", "true", "yes") else 0
        rows = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, name, hashed, is_admin, tel),
        )
        return ("added", "") if rows == 1 else ("invalid", "database insert failed")

    def import_books(self, path):
        records, error = self._read_or_error(path)
        if error:
            return False, error
        added, skipped, invalid = 0, 0, []
        for index, record in enumerate(records, 1):
            if not isinstance(record, dict):
                invalid.append(f"record {index}: not an object")
                continue
            book_id = _field(record, "BookId", "book_id")
            if book_id and book_service.get_book_by_id(book_id) is not None:
                skipped += 1
                continue
            ok, message = book_service.add_book(
                _field(record, "BookName", "title"),
                book_id,
                _field(record, "Auth", "author"),
                _field(record, "Category", "category") or None,
                _field(record, "Publisher", "publisher") or None,
                _field(record, "PublishTime", "publish_date") or None,
                _field(record, "NumStorage", "stock") or "0",
            )
            if ok:
                added += 1
            else:
                invalid.append(f"record {index}: {message}")
        log_operation("import_books", "admin", f"Imported from {path}: {added} added")
        return True, self._summary("book", added, skipped, invalid)

    @staticmethod
    def _summary(label, added, skipped, invalid):
        text = f"Import finished: {added} {label}(s) added, {skipped} skipped, {len(invalid)} invalid."
        if invalid:
            text += " First issues: " + "; ".join(invalid[:5])
        return text


import_export_service = ImportExportService()
