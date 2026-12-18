"""Backup/restore, automatic backups, and JSON/CSV import and export."""
import csv
import glob
import json
import os
import sqlite3
import threading
from dataclasses import asdict
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


def _normalize(raw):
    """Lower-case keys without separators; values as stripped strings."""
    result = {}
    for key, value in raw.items():
        norm = "".join(ch for ch in str(key).lower() if ch.isalnum())
        result[norm] = "" if value is None else str(value).strip()
    return result


def _first(row, *keys):
    for key in keys:
        if row.get(key):
            return row[key]
    return ""


class DataService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    # ----- backup and restore -------------------------------------------------
    @staticmethod
    def _copy_database(src_path, dest_path):
        src = sqlite3.connect(src_path)
        dst = sqlite3.connect(dest_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Copy the database to data/backup/library_backup_*.db. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
            log_operation("BACKUP", auth_service.actor_id(), f"file={dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    @staticmethod
    def _is_valid_library_db(path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            return REQUIRED_TABLES.issubset({row[0] for row in rows})
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Replace the live database with a backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup not found: {backup_path}")
            return False
        if not self._is_valid_library_db(backup_path):
            log_error("RESTORE", f"not a valid library backup: {backup_path}")
            return False
        self.backup_database()
        try:
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False
        log_operation("RESTORE", auth_service.actor_id(), f"from={backup_path}")
        return True

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return True
        interval_seconds = max(60.0, float(interval_hours) * 3600.0)
        self._stop_event.clear()

        def _worker():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=_worker, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"started, interval_hours={interval_hours}")
        return True

    def stop_auto_backup(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        self._thread = None

    # ----- export -------------------------------------------------------------
    @staticmethod
    def _export_path(name, ext, path):
        if path:
            return path
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{ext}")

    def export_users_csv(self, path=None):
        """Export user data as CSV (password hashes are never exported)."""
        try:
            target = self._export_path("users", "csv", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"])
                for user in user_service.get_all_users():
                    writer.writerow([user.student_id, user.name, user.is_admin, user.tel or "", user.create_time or ""])
            log_operation("EXPORT_USERS", auth_service.actor_id(), f"file={target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON."""
        try:
            target = self._export_path("books", "json", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            data = [asdict(book) for book in book_service.get_all_books()]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", auth_service.actor_id(), f"file={target}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None

    # ----- import -------------------------------------------------------------
    @staticmethod
    def _read_records(path, section):
        """Read dict records from a JSON or CSV file. Returns None on failure."""
        if not path:
            return None
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    if isinstance(data.get(section), list):
                        data = data[section]
                    else:
                        data = next((v for v in data.values() if isinstance(v, list)), [])
                if not isinstance(data, list):
                    return None
                return [item for item in data if isinstance(item, dict)]
            if ext == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    return [dict(row) for row in csv.DictReader(handle)]
            log_error("IMPORT", f"unsupported file format: {ext}")
            return None
        except FileNotFoundError:
            log_error("IMPORT", f"file not found: {path}")
        except PermissionError:
            log_error("IMPORT", f"permission denied: {path}")
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error, OSError) as exc:
            log_error("IMPORT", f"cannot parse {path}: {exc}")
        return None

    def import_users(self, path):
        records = self._read_records(path, "users")
        if records is None:
            return False, "Unable to read the file (missing, unsupported, unreadable or malformed). See the log."
        if not records:
            return False, "The file contains no user records."
        imported = skipped = failed = 0
        for raw in records:
            row = _normalize(raw)
            sid = _first(row, "studentid")
            if sid and user_service.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            ok, _ = user_service.register_user(sid, _first(row, "name"), _first(row, "password"), _first(row, "tel") or None)
            if not ok:
                failed += 1
                continue
            if _first(row, "isadmin").lower() in ("1", "true", "yes", "y"):
                user_service.set_admin_flag(sid, True)
            imported += 1
        log_operation("IMPORT_USERS", auth_service.actor_id(), f"imported={imported} skipped={skipped} failed={failed}")
        return True, f"Import finished: {imported} imported, {skipped} skipped (already exist), {failed} failed validation."

    def import_books(self, path):
        records = self._read_records(path, "books")
        if records is None:
            return False, "Unable to read the file (missing, unsupported, unreadable or malformed). See the log."
        if not records:
            return False, "The file contains no book records."
        imported = skipped = failed = 0
        for raw in records:
            row = _normalize(raw)
            book_id = _first(row, "bookid", "id")
            if book_id and book_service.get_book_by_id(book_id) is not None:
                skipped += 1
                continue
            ok, _ = book_service.add_book(
                book_name=_first(row, "bookname", "title"),
                book_id=book_id,
                auth=_first(row, "auth", "author"),
                category=_first(row, "category") or None,
                publisher=_first(row, "publisher") or None,
                publish_time=_first(row, "publishtime") or None,
                num_storage=_first(row, "numstorage", "stock") or 0,
            )
            if ok:
                imported += 1
            else:
                failed += 1
        log_operation("IMPORT_BOOKS", auth_service.actor_id(), f"imported={imported} skipped={skipped} failed={failed}")
        return True, f"Import finished: {imported} imported, {skipped} skipped (already exist), {failed} failed validation."


data_service = DataService()
