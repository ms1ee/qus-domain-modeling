"""Data import/export, backup/restore and automatic backup scheduling."""
import csv
import json
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

USER_EXPORT_FIELDS = ["studentId", "name", "tel", "isAdmin", "createTime"]
BACKUP_PREFIX = "library_backup_"


def _timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _ensure_parent(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _describe_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "file not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    if isinstance(exc, json.JSONDecodeError):
        return f"invalid JSON ({exc.msg})"
    return str(exc) or exc.__class__.__name__


def _clean_path(path):
    return "" if path is None else str(path).strip().strip('"').strip("'")


def _pick(item, *keys):
    for key in keys:
        if key in item and item[key] is not None:
            value = item[key]
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            text = str(value).strip()
            if text:
                return text
    return ""


class DataService:
    """Handles file based data exchange and database backup/recovery."""

    # ----- export -----------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV."""
        path = _clean_path(path) or os.path.join(FILE_PATHS["export_dir"], f"users_{_timestamp()}.csv")
        try:
            users = user_service.get_all_users()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                writer = csv.writer(fh)
                writer.writerow(USER_EXPORT_FIELDS)
                for u in users:
                    writer.writerow([u.studentId, u.name, u.tel or "", u.isAdmin, u.createTime or ""])
        except (OSError, ValueError) as exc:
            log_error("export_users", str(exc))
            return False, f"Export failed: {_describe_error(exc)}."
        log_operation("EXPORT_USERS", auth_service.current_user, f"path={path} count={len(users)}")
        return True, f"Exported {len(users)} users to {path}"

    def export_books_json(self, path=None):
        """Export book data as JSON."""
        path = _clean_path(path) or os.path.join(FILE_PATHS["export_dir"], f"books_{_timestamp()}.json")
        try:
            books = book_service.get_all_books()
            data = [
                {
                    "bookName": b.bookName,
                    "bookId": b.bookId,
                    "author": b.author,
                    "category": b.category,
                    "publisher": b.publisher,
                    "publishTime": b.publishTime,
                    "numStorage": b.numStorage,
                    "numCanBorrow": b.numCanBorrow,
                    "numBookinged": b.numBookinged,
                }
                for b in books
            ]
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except (OSError, ValueError) as exc:
            log_error("export_books", str(exc))
            return False, f"Export failed: {_describe_error(exc)}."
        log_operation("EXPORT_BOOKS", auth_service.current_user, f"path={path} count={len(books)}")
        return True, f"Exported {len(books)} books to {path}"

    # ----- import -----------------------------------------------------------
    def _load_records(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            with open(path, "r", encoding="utf-8-sig") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                for key in ("books", "users", "records", "data"):
                    if key in data and isinstance(data[key], list):
                        data = data[key]
                        break
                else:
                    raise ValueError("JSON object does not contain a list of records.")
            if not isinstance(data, list):
                raise ValueError("JSON root must be a list of records.")
            return [dict(item) for item in data if isinstance(item, dict)]
        if ext == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.DictReader(fh)
                records = []
                for row in reader:
                    clean = {}
                    for key, value in row.items():
                        if key is None:
                            continue
                        clean[key.strip()] = value.strip() if isinstance(value, str) else ""
                    records.append(clean)
                return records
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def import_books(self, path):
        path = _clean_path(path)
        if not path:
            return False, "No file path given."
        try:
            records = self._load_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Import failed: {_describe_error(exc)}."
        added, skipped, errors = 0, 0, []
        for index, rec in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                book_name=_pick(rec, "bookName", "book_name", "title", "BookName"),
                book_id=_pick(rec, "bookId", "book_id", "BookId", "id"),
                auth=_pick(rec, "author", "auth", "Auth"),
                category=_pick(rec, "category", "Category") or None,
                publisher=_pick(rec, "publisher", "Publisher") or None,
                publish_time=_pick(rec, "publishTime", "publish_time", "PublishTime") or None,
                num_storage=_pick(rec, "numStorage", "num_storage", "stock", "NumStorage") or "0",
            )
            if ok:
                added += 1
            else:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"Record {index}: {msg}")
        log_operation("IMPORT_BOOKS", auth_service.current_user, f"path={path} added={added} skipped={skipped}")
        summary = f"Import finished: {added} added, {skipped} skipped."
        if errors:
            summary += " First problems: " + " | ".join(errors)
        return True, summary

    def import_users(self, path):
        path = _clean_path(path)
        if not path:
            return False, "No file path given."
        try:
            records = self._load_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Import failed: {_describe_error(exc)}."
        added, skipped, errors = 0, 0, []
        for index, rec in enumerate(records, start=1):
            sid = _pick(rec, "studentId", "student_id", "StudentId", "id")
            ok, msg = user_service.register_user(
                sid,
                _pick(rec, "name", "Name"),
                _pick(rec, "password", "Password") or "",
                _pick(rec, "tel", "contact") or None,
            )
            if ok and _pick(rec, "isAdmin", "is_admin").lower() in ("1", "true", "yes"):
                user_service.set_user_privilege(sid, True)
            if ok:
                added += 1
            else:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"Record {index}: {msg}")
        log_operation("IMPORT_USERS", auth_service.current_user, f"path={path} added={added} skipped={skipped}")
        summary = f"Import finished: {added} added, {skipped} skipped."
        if errors:
            summary += " First problems: " + " | ".join(errors)
        return True, summary

    # ----- backup & recovery ------------------------------------------------
    @staticmethod
    def _copy_database(source, target):
        if not os.path.isfile(source):
            raise FileNotFoundError(source)
        _ensure_parent(target)
        src = sqlite3.connect(source)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns (bool, message)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            path = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{_timestamp()}.db")
            self._copy_database(db_manager.db_path, path)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return False, f"Backup failed: {_describe_error(exc)}."
        log_system_event("BACKUP_CREATED", path)
        return True, f"Backup created: {path}"

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        if not os.path.isdir(folder):
            return []
        names = [n for n in os.listdir(folder) if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
        return [os.path.join(folder, n) for n in sorted(names)]

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            count = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name IN ('user', 'book')"
            ).fetchone()[0]
            return count == 2
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        path = _clean_path(backup_path)
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        if not self._is_valid_backup(path):
            return False, "The selected file is not a valid library database backup."
        safety_ok, safety_msg = self.backup_database()
        try:
            db_manager.close_all()
            self._copy_database(path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {_describe_error(exc)}."
        if not init_database():
            return False, "Restore copied the file, but schema check failed. See logs."
        log_system_event("RESTORE", f"restored from {path}")
        extra = "A safety copy of the previous database was saved first." if safety_ok else safety_msg
        return True, f"Database restored from {path}. {extra}"


class AutoBackupScheduler:
    """Runs database backups periodically on a daemon thread."""

    def __init__(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        self.interval = max(60, int(interval_seconds))
        self._stop_event = threading.Event()
        self._thread = None

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="auto-backup", daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop_event.wait(self.interval):
            ok, msg = data_service.backup_database()
            log_system_event("AUTO_BACKUP", f"ok={ok} {msg}")

    def stop(self):
        self._stop_event.set()


data_service = DataService()
