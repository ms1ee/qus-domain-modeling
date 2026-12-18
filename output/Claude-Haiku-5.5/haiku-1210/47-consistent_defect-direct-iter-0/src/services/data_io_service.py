"""Batch import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os
import re
import sqlite3

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

USER_ALIASES = {
    "studentid": "StudentId", "id": "StudentId",
    "name": "Name",
    "password": "Password",
    "isadmin": "IsAdmin", "admin": "IsAdmin",
    "tel": "tel", "contact": "tel", "phone": "tel", "email": "tel",
}
BOOK_ALIASES = {
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "id": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}
MD5_PATTERN = re.compile(r"^[0-9a-fA-F]{32}$")


def _norm_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _clean(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value if value else None
    return value


def _map_record(raw, aliases):
    mapped = {}
    for key, value in raw.items():
        target = aliases.get(_norm_key(key))
        if target and target not in mapped:
            mapped[target] = _clean(value)
    return mapped


def _parse_flag(value):
    if value is None:
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return 1 if int(value) == 1 else 0
    return 1 if str(value).strip().lower() in ("1", "true", "yes", "y", "admin") else 0


def _export_path(prefix, fmt, path):
    if path:
        return path
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{fmt}")


def _write_rows(rows, fields, fmt, path):
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            if fmt == "csv":
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow({f: row.get(f) for f in fields})
            else:
                json.dump([{f: row.get(f) for f in fields} for row in rows],
                          handle, ensure_ascii=False, indent=2)
        return path
    except OSError as exc:
        log_error("export", f"cannot write {path}: {exc}")
        return None


def _load_records(path):
    """Read a JSON or CSV file into a list of dicts. Returns None on failure."""
    try:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        ext = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if ext == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    lists = [v for v in data.values() if isinstance(v, list)]
                    data = lists[0] if lists else None
                if not isinstance(data, list):
                    log_error("import", f"JSON structure not recognised: {path}")
                    return None
                return [item for item in data if isinstance(item, dict)]
            if ext == ".csv":
                return [dict(row) for row in csv.DictReader(handle)]
        log_error("import", f"unsupported file type: {path}")
        return None
    except (OSError, ValueError, csv.Error) as exc:
        log_error("import", f"cannot read {path}: {exc}")
        return None


def _validate_user_fields(sid, name, password, tel):
    ok, msg = validator.validate_student_id(sid or "")
    if not ok:
        return False, msg
    ok, msg = validator.validate_name(name or "")
    if not ok:
        return False, msg
    if not MD5_PATTERN.match(password or ""):
        ok, msg = validator.validate_password(password or "")
        if not ok:
            return False, msg
    if tel:
        ok, msg = validator.validate_tel(tel)
        if not ok:
            return False, msg
    return True, ""


def _summary(kind, imported, skipped, path):
    message = f"Imported {imported} {kind} record(s) from '{path}'. Skipped {len(skipped)}."
    if skipped:
        message += " Details: " + "; ".join(skipped[:5])
        if len(skipped) > 5:
            message += " ..."
    return message


class DataIOService:
    """Import and export of users and books."""

    def export_users(self, fmt="csv", path=None):
        """Export users (password hashes included) as CSV or JSON. Returns path or None."""
        fmt = (fmt or "").lower()
        if fmt not in ("csv", "json"):
            log_error("export_users", f"unsupported format: {fmt}")
            return None
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user ORDER BY StudentId")
        target = _write_rows(rows, USER_EXPORT_FIELDS, fmt, _export_path("users_export", fmt, path))
        if target:
            log_operation("export_users", auth_service.actor_id(),
                          f"format={fmt} count={len(rows)} path={target}")
        return target

    def export_books(self, fmt="json", path=None):
        """Export books as JSON or CSV. Returns path or None."""
        fmt = (fmt or "").lower()
        if fmt not in ("csv", "json"):
            log_error("export_books", f"unsupported format: {fmt}")
            return None
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
            "NumCanBorrow, NumBookinged FROM book ORDER BY BookId")
        target = _write_rows(rows, BOOK_EXPORT_FIELDS, fmt, _export_path("books_export", fmt, path))
        if target:
            log_operation("export_books", auth_service.actor_id(),
                          f"format={fmt} count={len(rows)} path={target}")
        return target

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (bool success, str message)."""
        records = _load_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and that it is a valid JSON or CSV file."
        imported, skipped = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _map_record(raw, USER_ALIASES)
            sid = rec.get("StudentId") or ""
            name = rec.get("Name") or ""
            password = rec.get("Password") or ""
            tel = rec.get("tel") or None
            ok, msg = _validate_user_fields(sid, name, password, tel)
            if not ok:
                skipped.append(f"row {index}: {msg}")
                continue
            hashed = password if MD5_PATTERN.match(password) else encryptor.md5_hash(password)
            flag = _parse_flag(rec.get("IsAdmin"))
            try:
                with db_manager.transaction() as conn:
                    if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                        skipped.append(f"row {index}: student ID {sid} already exists")
                    else:
                        conn.execute(
                            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) "
                            "VALUES (?, ?, ?, ?, ?)", (sid, name, hashed, flag, tel))
                        imported += 1
            except sqlite3.Error as exc:
                log_error("import_users", str(exc))
                skipped.append(f"row {index}: database error")
        log_operation("import_users", auth_service.actor_id(),
                      f"path={path} imported={imported} skipped={len(skipped)}")
        return True, _summary("user", imported, skipped, path)

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool success, str message)."""
        records = _load_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and that it is a valid JSON or CSV file."
        imported, skipped = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _map_record(raw, BOOK_ALIASES)
            ok, msg = book_service.add_book(
                rec.get("BookName") or "",
                rec.get("BookId") or "",
                rec.get("Auth") or "",
                category=rec.get("Category"),
                publisher=rec.get("Publisher"),
                publish_time=rec.get("PublishTime"),
                num_storage=rec.get("NumStorage") or 0,
            )
            if ok:
                imported += 1
            else:
                skipped.append(f"row {index}: {msg}")
        log_operation("import_books", auth_service.actor_id(),
                      f"path={path} imported={imported} skipped={len(skipped)}")
        return True, _summary("book", imported, skipped, path)


data_io_service = DataIOService()
