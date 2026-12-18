"""Batch import and export of user and book data (CSV and JSON)."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_PATTERN = re.compile(r"[0-9a-fA-F]{32}")
TRUE_VALUES = {"1", "true", "yes", "y", "admin"}
MAX_REPORTED_ERRORS = 5


def _text(value):
    return "" if value is None else str(value).strip()


def _normalize_record(record):
    """Lower-case keys and strip punctuation so 'Book_Name', 'bookName' and 'BookName' all match."""
    return {re.sub(r"[^a-z]", "", str(key).lower()): _text(value) for key, value in record.items()}


def _default_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _read_records(file_path):
    """Read JSON (list of objects) or CSV records. Returns (records | None, message)."""
    path = _text(file_path).strip('"').strip("'")
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                candidates = [value for value in data.values() if isinstance(value, list)]
                data = candidates[0] if candidates else None
            if not isinstance(data, list):
                return None, "The JSON file must contain a list of records."
            return data, ""
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle)), ""
        return None, "Unsupported file type. Please use a .json or .csv file."
    except FileNotFoundError:
        return None, f"File not found: {path}"
    except PermissionError:
        return None, f"Permission denied when reading: {path}"
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON format: {exc}"
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        log_error("IMPORT", f"{path}: {exc}")
        return None, "The file could not be read."


class DataService:
    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) to CSV. Returns the path or None."""
        path = file_path or _default_path("users_export", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([
                        user["StudentId"], user["Name"], user["IsAdmin"],
                        user["tel"] or "", user["CreateTime"], user["UpdateTime"],
                    ])
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT_USERS", auth_service.current_actor(), f"file={path} count={len(users)}")
        return path

    def export_books_json(self, file_path=None):
        """Export book data to JSON. Returns the path or None."""
        path = file_path or _default_path("books_export", "json")
        try:
            books = book_service.get_all_books()
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT_BOOKS", auth_service.current_actor(), f"file={path} count={len(books)}")
        return path

    def import_books(self, file_path):
        """Batch import books from JSON or CSV.

        Returns (True, summary) when the file was read, or False when the file cannot be read.
        """
        records, message = _read_records(file_path)
        if records is None:
            print(f"[ERROR] {message}")
            return False
        added = skipped = failed = 0
        problems = []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                failed += 1
                problems.append(f"record {index}: not an object")
                continue
            rec = _normalize_record(raw)
            ok, result = book_service.add_book(
                rec.get("bookname", ""),
                rec.get("bookid", ""),
                rec.get("auth") or rec.get("author", ""),
                rec.get("category") or None,
                rec.get("publisher") or None,
                rec.get("publishtime") or None,
                rec.get("numstorage") or "0",
            )
            if ok:
                added += 1
            elif "already exists" in result:
                skipped += 1
            else:
                failed += 1
                problems.append(f"record {index}: {result}")
        lines = [f"Import finished: {added} added, {skipped} skipped (duplicate IDs), {failed} failed."]
        lines += [f"  - {item}" for item in problems[:MAX_REPORTED_ERRORS]]
        log_operation("IMPORT_BOOKS", auth_service.current_actor(),
                      f"file={file_path} added={added} skipped={skipped} failed={failed}")
        return True, "\n".join(lines)

    def import_users(self, file_path):
        """Batch import users from JSON or CSV. Passwords may be plain text or 32-char MD5 hashes.

        Returns (True, summary) when the file was read, or False when the file cannot be read.
        """
        records, message = _read_records(file_path)
        if records is None:
            print(f"[ERROR] {message}")
            return False
        added = skipped = failed = 0
        problems = []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                failed += 1
                problems.append(f"record {index}: not an object")
                continue
            rec = _normalize_record(raw)
            student_id = rec.get("studentid", "")
            name = rec.get("name", "")
            tel = rec.get("tel") or None
            is_admin = rec.get("isadmin", "").lower() in TRUE_VALUES
            password = rec.get("password", "")

            ok, problem = validator.validate_student_id(student_id)
            if not ok:
                failed += 1
                problems.append(f"record {index}: {problem}")
                continue
            ok, problem = validator.validate_name(name)
            if not ok:
                failed += 1
                problems.append(f"record {index}: {problem}")
                continue
            ok, problem = validator.validate_tel(tel)
            if not ok:
                failed += 1
                problems.append(f"record {index}: {problem}")
                continue
            if HASH_PATTERN.fullmatch(password):
                password_hash = password.lower()
            else:
                ok, problem = validator.validate_password(password)
                if not ok:
                    failed += 1
                    problems.append(f"record {index}: {problem}")
                    continue
                password_hash = encryptor.md5_hash(password)

            ok, result = user_service.create_user_record(student_id, name, password_hash, tel, is_admin)
            if ok:
                added += 1
            elif "already registered" in result:
                skipped += 1
            else:
                failed += 1
                problems.append(f"record {index}: {result}")
        lines = [f"Import finished: {added} added, {skipped} skipped (existing IDs), {failed} failed."]
        lines += [f"  - {item}" for item in problems[:MAX_REPORTED_ERRORS]]
        log_operation("IMPORT_USERS", auth_service.current_actor(),
                      f"file={file_path} added={added} skipped={skipped} failed={failed}")
        return True, "\n".join(lines)


data_service = DataService()
