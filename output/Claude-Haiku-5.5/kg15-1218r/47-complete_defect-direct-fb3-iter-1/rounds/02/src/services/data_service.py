"""Import/export of user and book data, database backup/restore and automatic backups."""
import csv
import glob
import json
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

_auto_backup_thread = None


def _actor():
    return auth_service.current_student_id()


def _default_path(name):
    return os.path.join(FILE_PATHS["export_dir"], name)


def _ensure_parent(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _file_error(exc, path):
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {path}"
    if isinstance(exc, ValueError):
        return f"Invalid file content: {exc}"
    return f"File operation failed: {exc}"


def _write_csv(path, fields, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path, rows):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)


def _load_records(path, section):
    """Read records from a JSON (list or dict with a section key) or CSV file."""
    lowered = path.lower()
    if lowered.endswith(".json"):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            data = data.get(section, [])
        if not isinstance(data, list):
            raise ValueError(f"JSON must contain a list of {section} records.")
        return [item for item in data if isinstance(item, dict)]
    if lowered.endswith(".csv"):
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


def _pick(record, *names):
    lowered = {str(key).strip().lower(): value for key, value in record.items() if key is not None}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def export_users(file_path=None):
    """Export users (without password hashes). CSV by default; JSON if the path ends with .json."""
    path = file_path or _default_path("users.csv")
    try:
        rows = [{key: user.get(key) for key in USER_EXPORT_FIELDS} for user in user_service.get_all_users()]
        _ensure_parent(path)
        if path.lower().endswith(".json"):
            _write_json(path, rows)
        else:
            _write_csv(path, USER_EXPORT_FIELDS, rows)
    except DatabaseError:
        return False, "Export failed due to a database error."
    except (OSError, ValueError) as exc:
        log_error("export users", str(exc))
        return False, _file_error(exc, path)
    log_operation("export users", _actor(), f"{len(rows)} record(s) to {path}")
    return True, f"Exported {len(rows)} user(s) to {path}."


def export_books(file_path=None):
    """Export books. JSON by default; CSV if the path ends with .csv."""
    path = file_path or _default_path("books.json")
    try:
        rows = [{key: book.get(key) for key in BOOK_EXPORT_FIELDS} for book in book_service.get_all_books()]
        _ensure_parent(path)
        if path.lower().endswith(".csv"):
            _write_csv(path, BOOK_EXPORT_FIELDS, rows)
        else:
            _write_json(path, rows)
    except DatabaseError:
        return False, "Export failed due to a database error."
    except (OSError, ValueError) as exc:
        log_error("export books", str(exc))
        return False, _file_error(exc, path)
    log_operation("export books", _actor(), f"{len(rows)} record(s) to {path}")
    return True, f"Exported {len(rows)} book(s) to {path}."


def import_books(file_path):
    """Batch import books from a JSON or CSV file. Returns (bool, str)."""
    try:
        records = _load_records(file_path, "books")
    except (OSError, ValueError) as exc:
        log_error("import books", str(exc))
        return False, _file_error(exc, file_path)
    added, failed = 0, []
    for index, item in enumerate(records, start=1):
        ok, message = book_service.add_book(
            book_name=_pick(item, "BookName", "book_name", "title"),
            book_id=_pick(item, "BookId", "book_id", "id"),
            auth=_pick(item, "Auth", "author", "auth"),
            category=_pick(item, "Category", "category"),
            publisher=_pick(item, "Publisher", "publisher"),
            publish_time=_pick(item, "PublishTime", "publish_time"),
            num_storage=_pick(item, "NumStorage", "num_storage", "stock") or 0)
        if ok:
            added += 1
        else:
            failed.append(f"record {index}: {message}")
    log_operation("import books", _actor(), f"file={file_path} added={added} failed={len(failed)}")
    summary = f"Imported {added} of {len(records)} book record(s)."
    if failed:
        summary += " Problems: " + "; ".join(failed[:5])
        if len(failed) > 5:
            summary += " ..."
    return True, summary


def import_users(file_path):
    """Batch import users from a JSON or CSV file. Passwords are hashed on import."""
    try:
        records = _load_records(file_path, "users")
    except (OSError, ValueError) as exc:
        log_error("import users", str(exc))
        return False, _file_error(exc, file_path)
    added, failed = 0, []
    for index, item in enumerate(records, start=1):
        sid = _pick(item, "StudentId", "student_id", "id") or ""
        ok, message = user_service.register_user(
            sid,
            _pick(item, "Name", "name") or "",
            _pick(item, "Password", "password") or "",
            _pick(item, "tel", "contact", "Contact"))
        if not ok:
            failed.append(f"record {index}: {message}")
            continue
        added += 1
        flag = _pick(item, "IsAdmin", "is_admin")
        if flag and flag.lower() in ("1", "true", "yes", "y"):
            user_service.set_user_role(sid, True, _actor())
    log_operation("import users", _actor(), f"file={file_path} added={added} failed={len(failed)}")
    summary = f"Imported {added} of {len(records)} user record(s)."
    if failed:
        summary += " Problems: " + "; ".join(failed[:5])
        if len(failed) > 5:
            summary += " ..."
    return True, summary


def _copy_database(source_path, target_path):
    source = sqlite3.connect(source_path)
    try:
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


def backup_database():
    """Copy the database to data/backup/library_backup_*.db. Returns the path or None."""
    path = None
    try:
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        _copy_database(db_manager.db_path, path)
    except (sqlite3.Error, OSError) as exc:
        log_error("backup database", str(exc))
        return None
    log_system_event("backup database", path)
    return path


def list_backups():
    pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
    return sorted(glob.glob(pattern))


def restore_database(backup_path):
    """Restore the database from a backup file. Returns (bool, str)."""
    if not backup_path or not os.path.isfile(backup_path):
        return False, "Backup file not found."
    if not backup_path.lower().endswith(".db"):
        return False, "Only .db backup files can be restored in SQLite mode."
    try:
        check = sqlite3.connect(backup_path)
        try:
            check.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
        finally:
            check.close()
        db_manager.close_all()
        _copy_database(backup_path, db_manager.db_path)
    except (sqlite3.Error, OSError) as exc:
        log_error("restore database", str(exc))
        return False, "Restore failed: the backup file is invalid or could not be read."
    init_database(verbose=False)
    log_operation("restore database", _actor(), backup_path)
    return True, f"Database restored from {backup_path}."


def start_auto_backup(interval_seconds=BACKUP_INTERVAL_SECONDS):
    """Start a daemon thread that backs up the database periodically."""
    global _auto_backup_thread
    if _auto_backup_thread is not None and _auto_backup_thread.is_alive():
        return _auto_backup_thread

    def _loop():
        while True:
            threading.Event().wait(interval_seconds)
            backup_database()

    _auto_backup_thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
    _auto_backup_thread.start()
    log_system_event("auto backup", f"scheduled every {interval_seconds} seconds")
    return _auto_backup_thread
