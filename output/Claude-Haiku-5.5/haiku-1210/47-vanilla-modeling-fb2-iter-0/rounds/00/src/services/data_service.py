"""Data import/export, backup and recovery services."""
import csv
import json
import os
import re
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DB_ERRORS, db_manager, init_database
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

HASH_PATTERN = re.compile(r"[0-9a-fA-F]{32}")
USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime"]
BACKUP_PREFIX = "library_backup_"


def _timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _norm_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _to_int(value, default=0):
    if value is None:
        return default
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip().lower()
    if text in ("true", "yes"):
        return 1
    if text in ("false", "no"):
        return 0
    try:
        return int(float(text))
    except (ValueError, OverflowError):
        return default


class _AutoBackupWorker(threading.Thread):
    def __init__(self, interval, callback):
        super().__init__(name="auto-backup", daemon=True)
        self._interval = interval
        self._callback = callback
        self._stop_event = threading.Event()

    def run(self):
        while not self._stop_event.wait(self._interval):
            try:
                self._callback()
            except Exception as exc:
                log_error("auto_backup", str(exc))

    def stop(self):
        self._stop_event.set()


class DataService:
    def __init__(self):
        self._auto_worker = None
        self._worker_lock = threading.Lock()

    @staticmethod
    def _target_path(name, extension, path):
        if path:
            return path
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{_timestamp()}.{extension}")

    def export_users_csv(self, path=None):
        """Export all user accounts to CSV. Returns the file path, or None on failure."""
        try:
            target = self._target_path("users", "csv", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_FIELDS)
                for user in users:
                    writer.writerow([user.student_id, user.name, user.password,
                                     user.is_admin, user.tel or "", user.create_time or ""])
            log_operation("EXPORT_USERS", auth_service.operator_id(),
                          f"file={target} count={len(users)}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export all book records to JSON. Returns the file path, or None on failure."""
        try:
            target = self._target_path("books", "json", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            books = [book.to_dict() for book in book_service.get_all_books()]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", auth_service.operator_id(),
                          f"file={target} count={len(books)}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None

    @staticmethod
    def _read_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                records = []
                for value in data.values():
                    if isinstance(value, list):
                        records.extend(value)
                return records
            raise ValueError("JSON root must be an object or an array.")
        if extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Please use .json or .csv.")

    def import_data(self, path):
        """Import users and/or books from a JSON or CSV file. Returns (bool, message)."""
        if not path or not os.path.isfile(path):
            return False, f"File not found: {path}"
        try:
            records = self._read_records(path)
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_data", str(exc))
            return False, f"Could not read the file: {exc}"
        imported = failed = skipped = 0
        for record in records:
            if not isinstance(record, dict):
                failed += 1
                continue
            normalized = {_norm_key(k): v for k, v in record.items() if k is not None}
            if "studentid" in normalized:
                success = self._import_user(normalized)
            elif "bookid" in normalized:
                success = self._import_book(normalized)
            else:
                skipped += 1
                continue
            if success:
                imported += 1
            else:
                failed += 1
        log_operation("IMPORT", auth_service.operator_id(),
                      f"file={path} imported={imported} failed={failed} skipped={skipped}")
        return True, f"Import finished: {imported} imported, {failed} failed, {skipped} skipped."

    def _import_user(self, rec):
        student_id = _text(rec.get("studentid"))
        name = _text(rec.get("name"))
        password = _text(rec.get("password"))
        tel = _text(rec.get("tel"))
        if not validator.validate_student_id(student_id)[0]:
            return False
        if not validator.validate_name(name)[0]:
            return False
        if not validator.validate_tel(tel)[0]:
            return False
        if not password:
            return False
        if HASH_PATTERN.fullmatch(password):
            password = password.lower()
        else:
            if not validator.validate_password(password)[0]:
                return False
            password = encryptor.md5_hash(password)
        if user_service.get_user_by_id(student_id) is not None:
            return False
        is_admin = 1 if _to_int(rec.get("isadmin"), 0) == 1 else 0
        return db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (student_id, name, password, is_admin, tel)) == 1

    def _import_book(self, rec):
        ok, _ = book_service.add_book(
            book_name=_text(rec.get("bookname")),
            book_id=_text(rec.get("bookid")),
            auth=_text(rec.get("auth")) or _text(rec.get("author")),
            category=_text(rec.get("category")),
            publisher=_text(rec.get("publisher")),
            publish_time=_text(rec.get("publishtime")),
            num_storage=_to_int(rec.get("numstorage"), 0),
        )
        return ok

    def backup_database(self):
        """Create a timestamped copy of the database. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            destination = os.path.join(FILE_PATHS["backup_dir"],
                                       f"{BACKUP_PREFIX}{_timestamp()}.db")
            source = sqlite3.connect(db_manager.db_path)
            try:
                target = sqlite3.connect(destination)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_system_event("BACKUP", f"database backed up to {destination}")
            return destination
        except DB_ERRORS as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        try:
            names = os.listdir(FILE_PATHS["backup_dir"])
        except OSError:
            return []
        return sorted(os.path.join(FILE_PATHS["backup_dir"], n) for n in names
                      if n.startswith(BACKUP_PREFIX) and n.endswith(".db"))

    def restore_database(self, backup_path):
        """Replace the active database with a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                check.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            finally:
                check.close()
        except DB_ERRORS as exc:
            log_error("restore", f"invalid backup file: {exc}")
            return False
        self.backup_database()  # safety copy of the current state
        db_manager.close_all()
        try:
            source = sqlite3.connect(backup_path)
            try:
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except DB_ERRORS as exc:
            log_error("restore", str(exc))
            return False
        init_database()
        log_operation("RESTORE", auth_service.operator_id(), f"restored from {backup_path}")
        return True

    def start_auto_backup(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start periodic background backups. Returns False if already running."""
        with self._worker_lock:
            if self._auto_worker is not None and self._auto_worker.is_alive():
                return False
            self._auto_worker = _AutoBackupWorker(interval_seconds, self.backup_database)
            self._auto_worker.start()
        log_system_event("AUTO_BACKUP", f"started, interval={interval_seconds}s")
        return True

    def stop_auto_backup(self):
        with self._worker_lock:
            if self._auto_worker is not None:
                self._auto_worker.stop()
                self._auto_worker = None

    def auto_backup_running(self):
        return self._auto_worker is not None and self._auto_worker.is_alive()


data_service = DataService()
