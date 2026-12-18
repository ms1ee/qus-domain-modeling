"""Batch import and export of users (CSV/JSON) and books (JSON/CSV)."""
import csv
import json
import os
import re
from datetime import datetime

from config import settings
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation


def _norm_key(key):
    return re.sub(r"[^a-z]", "", str(key).lower())


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return value
    return None


def _as_text(value):
    return "" if value is None else str(value).strip()


def _as_int_text(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        return str(int(float(str(value).strip())))
    except ValueError:
        return str(value).strip()


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    """Exports and imports users and books. Export methods return a path or None; import methods return (bool, message)."""

    def _default_path(self, name, extension):
        os.makedirs(settings.FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(settings.FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        target = _as_text(path) or self._default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "Tel", "IsAdmin", "CreateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, user.tel or "",
                                     user.is_admin, user.create_time or ""])
            log_operation("export_users", auth_service.current_user and auth_service.current_user.student_id,
                          f"file={target} count={len(users)}")
            return target
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        target = _as_text(path) or self._default_path("books", "json")
        try:
            books = book_service.get_all_books()
            data = [{
                "BookName": b.book_name,
                "BookId": b.book_id,
                "Auth": b.author,
                "Category": b.category,
                "Publisher": b.publisher,
                "PublishTime": b.publish_time,
                "NumStorage": b.num_storage,
                "NumCanBorrow": b.num_can_borrow,
                "NumBookinged": b.num_bookinged,
            } for b in books]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
            log_operation("export_books", auth_service.current_user and auth_service.current_user.student_id,
                          f"file={target} count={len(data)}")
            return target
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None

    def _read_records(self, path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data", "items"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [r for r in data if isinstance(r, dict)]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use .json or .csv.")

    def _current_operator(self):
        user = auth_service.current_user
        return user.student_id if user else "system"

    def import_users(self, path):
        """Import users. Passwords must be present in the file; they are hashed before storage."""
        try:
            records = self._read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (ValueError, UnicodeDecodeError) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            log_error("import_users", str(exc))
            return False, "The file could not be read."
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            norm = {_norm_key(k): v for k, v in record.items()}
            sid = _as_text(_pick(norm, "studentid", "id"))
            name = _as_text(_pick(norm, "name"))
            password = _pick(norm, "password")
            tel = _pick(norm, "tel", "contact")
            ok, message = user_service.register_user(
                sid, name, "" if password is None else str(password),
                _as_text(tel) or None)
            if ok:
                imported += 1
                role = _pick(norm, "isadmin", "admin")
                if role is not None and _truthy(role):
                    user_service.set_user_role(sid, True, operator_id=self._current_operator())
            else:
                errors.append(f"record {index}: {message}")
        log_operation("import_users", self._current_operator(), f"file={path} imported={imported}")
        summary = f"Imported {imported} of {len(records)} user(s). Failed: {len(errors)}."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        return imported > 0 or not records, summary

    def import_books(self, path):
        """Import books. Each record is validated with the same rules as manual entry."""
        try:
            records = self._read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (ValueError, UnicodeDecodeError) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            log_error("import_books", str(exc))
            return False, "The file could not be read."
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            norm = {_norm_key(k): v for k, v in record.items()}
            stock = _as_int_text(_pick(norm, "numstorage", "stock", "quantity"))
            ok, message = book_service.add_book(
                book_name=_as_text(_pick(norm, "bookname", "title")),
                book_id=_as_text(_pick(norm, "bookid", "id")),
                auth=_as_text(_pick(norm, "auth", "author")),
                category=_as_text(_pick(norm, "category")) or None,
                publisher=_as_text(_pick(norm, "publisher")) or None,
                publish_time=_as_text(_pick(norm, "publishtime", "publishdate")) or None,
                num_storage=stock if stock is not None else 0,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        log_operation("import_books", self._current_operator(), f"file={path} imported={imported}")
        summary = f"Imported {imported} of {len(records)} book(s). Failed: {len(errors)}."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        return imported > 0 or not records, summary


data_io_service = DataIOService()
