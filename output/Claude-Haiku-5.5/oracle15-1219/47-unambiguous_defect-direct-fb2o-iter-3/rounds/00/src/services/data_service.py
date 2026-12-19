"""Data import/export, backup, restore and automatic backup scheduling."""
import csv
import json
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from services.book_service import book_service
from services.session import actor
from services.user_service import user_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _ensure_parent(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _normalise_key(key):
    return str(key).strip().lower().replace("_", "").replace(" ", "")


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _truthy(text):
    return str(text).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataService:
    # ---------- reading import files ----------
    def _read_records(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                lists = [value for value in data.values() if isinstance(value, list)]
                data = lists[0] if lists else [data]
            if not isinstance(data, list):
                raise ValueError("JSON content must be a list of records.")
            return [{_normalise_key(k): v for k, v in item.items()} for item in data if isinstance(item, dict)]
        if ext == ".csv":
            with open(path, "r", newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                return [{_normalise_key(k): v for k, v in row.items() if k} for row in reader]
        raise ValueError("Unsupported file type. Please use a .json or .csv file.")

    def _load_file(self, path):
        """Returns (records, error_message). records is None on failure."""
        if not path:
            return None, "No file path was given."
        try:
            return self._read_records(path), ""
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except (ValueError, csv.Error) as exc:
            return None, f"Could not parse the file: {exc}"
        except OSError as exc:
            return None, f"File error: {exc}"

    # ---------- import ----------
    def import_books(self, path):
        records, error = self._load_file(path)
        if records is None:
            log_error("import_books", error)
            return False, error
        imported = 0
        skipped = []
        for index, rec in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                book_name=_pick(rec, "bookname", "title", "name"),
                book_id=_pick(rec, "bookid", "id", "isbn"),
                auth=_pick(rec, "auth", "author"),
                category=_pick(rec, "category") or None,
                publisher=_pick(rec, "publisher") or None,
                publish_time=_pick(rec, "publishtime", "date") or None,
                num_storage=_pick(rec, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                imported += 1
            else:
                skipped.append(f"record {index}: {msg}")
        log_operation("import_books", actor(), f"file={path} imported={imported} skipped={len(skipped)}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if skipped:
            summary += " Skipped: " + "; ".join(skipped[:5]) + (" ..." if len(skipped) > 5 else "")
        return imported > 0, summary

    def import_users(self, path):
        records, error = self._load_file(path)
        if records is None:
            log_error("import_users", error)
            return False, error
        imported = 0
        skipped = []
        for index, rec in enumerate(records, start=1):
            ok, msg = user_service.create_user(
                student_id=_pick(rec, "studentid", "id"),
                name=_pick(rec, "name"),
                password=_pick(rec, "password"),
                tel=_pick(rec, "tel", "contact") or None,
                is_admin=_truthy(_pick(rec, "isadmin", "admin")),
            )
            if ok:
                imported += 1
            else:
                skipped.append(f"record {index}: {msg}")
        log_operation("import_users", actor(), f"file={path} imported={imported} skipped={len(skipped)}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if skipped:
            summary += " Skipped: " + "; ".join(skipped[:5]) + (" ..." if len(skipped) > 5 else "")
        return imported > 0, summary

    # ---------- export ----------
    def export_users_csv(self, path=None):
        path = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_timestamp()}.csv")
        rows = user_service.get_all_users()
        try:
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export_users", actor(), f"file={path} rows={len(rows)}")
        return True, f"Exported {len(rows)} user record(s) to {path}"

    def export_books_json(self, path=None):
        path = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_timestamp()}.json")
        rows = book_service.get_all_books()
        try:
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export_books", actor(), f"file={path} rows={len(rows)}")
        return True, f"Exported {len(rows)} book record(s) to {path}"

    def export_books_csv(self, path=None):
        path = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_timestamp()}.csv")
        rows = book_service.get_all_books()
        try:
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except (OSError, csv.Error) as exc:
            log_error("export_books_csv", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export_books", actor(), f"file={path} rows={len(rows)}")
        return True, f"Exported {len(rows)} book record(s) to {path}"

    # ---------- backup and restore ----------
    def backup_database(self):
        """Copy the live database into data/backup. Returns (success, message)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{_timestamp()}.db")
            source = sqlite3.connect(db_manager.db_path)
            target = sqlite3.connect(dest)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return False, f"Backup failed: {exc}"
        log_system_event("backup", f"created {dest}")
        return True, f"Backup created: {dest}"

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            names = [name for name in os.listdir(folder)
                     if name.startswith("library_backup_") and name.endswith(".db")]
        except OSError:
            return []
        return sorted(os.path.join(folder, name) for name in names)

    def restore_database(self, path):
        """Restore the database from a backup file. Returns (success, message)."""
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            probe = sqlite3.connect(path)
            try:
                tables = {row[0] for row in probe.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                probe.close()
        except sqlite3.Error as exc:
            return False, f"The file is not a valid SQLite backup: {exc}"
        if "user" not in tables or "book" not in tables:
            return False, "The selected file does not contain the library tables."
        self.backup_database()  # safety copy of current data before overwriting
        try:
            db_manager.close_all()
            _ensure_parent(db_manager.db_path)
            source = sqlite3.connect(path)
            target = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False, f"Restore failed: {exc}"
        init_database()
        log_system_event("restore", f"restored from {path}")
        return True, f"Database restored from {path}."


class AutoBackupScheduler:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        if self.is_running():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, args=(interval_hours * 3600,), daemon=True)
        self._thread.start()
        log_system_event("auto_backup", f"scheduler started, interval={interval_hours}h")
        return True

    def _run(self, seconds):
        while not self._stop_event.wait(seconds):
            data_service.backup_database()

    def stop(self):
        self._stop_event.set()


data_service = DataService()
backup_scheduler = AutoBackupScheduler()
