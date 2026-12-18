"""Data import/export (JSON/CSV), database backup and restore, and automatic backups."""
import csv
import datetime
import glob
import json
import os
import shutil
import sqlite3
import threading

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS, EXPORT_DIR
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager, init_database
from utils.logger import log_error, log_operation

BOOK_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]
USER_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel"]
BOOK_ALIASES = {
    "title": "BookName", "book_name": "BookName", "book_id": "BookId", "author": "Auth",
    "publish_time": "PublishTime", "publication_time": "PublishTime",
    "stock": "NumStorage", "num_storage": "NumStorage",
}
USER_ALIASES = {
    "student_id": "StudentId", "is_admin": "IsAdmin", "contact": "tel", "phone": "tel", "email": "tel",
}
SQLITE_HEADER = b"SQLite format 3\x00"


def _stamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _normalize(record, canonical_fields, aliases):
    lookup = {field.lower(): field for field in canonical_fields}
    lookup.update(aliases)
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        target = lookup.get(str(key).strip().lower())
        if target:
            result[target] = "" if value is None else str(value).strip()
    return result


def _read_records(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            found = None
            for value in data.values():
                if isinstance(value, list):
                    found = value
                    break
            if found is None:
                raise ValueError("JSON object does not contain a list of records.")
            data = found
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [record for record in data if isinstance(record, dict)]
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh))
    raise ValueError("Unsupported file format; use a .json or .csv file.")


def _load(path):
    if not path:
        return None, "No file path was given."
    try:
        return _read_records(path), None
    except FileNotFoundError:
        return None, "File not found."
    except PermissionError:
        return None, "Permission denied while reading the file."
    except (OSError, ValueError, csv.Error) as exc:
        return None, f"Cannot read file: {exc}"


def _write_records(path, fmt, fields, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if fmt == "json":
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=2)
    else:
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)


def _copy_database(src, dst):
    source = sqlite3.connect(src, timeout=10)
    try:
        target = sqlite3.connect(dst)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()


class DataService:
    # ---------- export ----------
    def _export(self, kind, fmt, path, fields, row_builder):
        fmt = (fmt or "").lower()
        if fmt not in ("json", "csv"):
            return False, "Unsupported format. Use json or csv."
        try:
            rows = row_builder()
            target = path or os.path.join(EXPORT_DIR, f"{kind}_{_stamp()}.{fmt}")
            _write_records(target, fmt, fields, rows)
        except (OSError, ValueError, DatabaseError) as exc:
            log_error(f"export_{kind}", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("EXPORT", None, f"Exported {len(rows)} {kind} record(s) to {target}")
        return True, f"Exported {len(rows)} {kind} record(s) to {target}."

    def export_books(self, fmt="json", path=None):
        def build():
            return [{f: ("" if r.get(f) is None else r.get(f)) for f in BOOK_FIELDS}
                    for r in book_service.list_books()]
        return self._export("books", fmt, path, BOOK_FIELDS, build)

    def export_users(self, fmt="csv", path=None):
        def build():
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user ORDER BY StudentId")
            return [{k: ("" if r[k] is None else r[k]) for k in USER_FIELDS} for r in rows]
        return self._export("users", fmt, path, USER_FIELDS, build)

    # ---------- import ----------
    def import_books(self, path):
        records, error = _load(path)
        if error:
            return False, error
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, BOOK_FIELDS, BOOK_ALIASES)
            ok, msg = book_service.add_book(
                rec.get("BookName", ""), rec.get("BookId", ""), rec.get("Auth", ""),
                rec.get("Category") or None, rec.get("Publisher") or None,
                rec.get("PublishTime") or None, rec.get("NumStorage") or 0)
            if ok:
                added += 1
            elif len(errors) < 5:
                errors.append(f"row {index}: {msg}")
        skipped = len(records) - added
        log_operation("IMPORT_BOOKS", None, f"file={path} added={added} skipped={skipped}")
        summary = f"Imported {added} of {len(records)} book record(s); {skipped} skipped."
        if errors:
            summary += " Problems: " + "; ".join(errors)
        return True, summary

    def import_users(self, path):
        records, error = _load(path)
        if error:
            return False, error
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, USER_FIELDS, USER_ALIASES)
            is_admin = 1 if rec.get("IsAdmin", "0").lower() in ("1", "true", "yes", "y") else 0
            ok, msg = user_service.import_user(rec.get("StudentId", ""), rec.get("Name", ""),
                                               rec.get("Password", ""), rec.get("tel") or None, is_admin)
            if ok:
                added += 1
            elif len(errors) < 5:
                errors.append(f"row {index}: {msg}")
        skipped = len(records) - added
        log_operation("IMPORT_USERS", None, f"file={path} added={added} skipped={skipped}")
        summary = f"Imported {added} of {len(records)} user record(s); {skipped} skipped."
        if errors:
            summary += " Problems: " + "; ".join(errors)
        return True, summary

    # ---------- backup & restore ----------
    def create_backup(self):
        """Create a consistent copy of the database in data/backup. Returns (success, path_or_message)."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            target = os.path.join(BACKUP_DIR, f"library_backup_{_stamp()}.db")
            _copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return False, f"Backup failed: {exc}"
        log_operation("BACKUP", None, f"Created backup {target}")
        return True, target

    def list_backups(self):
        return sorted(glob.glob(os.path.join(BACKUP_DIR, "library_backup_*.db")), reverse=True)

    def restore_backup(self, path):
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            with open(path, "rb") as fh:
                header = fh.read(16)
        except OSError as exc:
            log_error("restore_backup", str(exc))
            return False, f"Cannot read backup file: {exc}"
        if header != SQLITE_HEADER:
            return False, "The selected file is not a valid SQLite database backup."
        safety_ok, safety = self.create_backup()
        if not safety_ok:
            return False, f"Restore cancelled because the safety backup failed. {safety}"
        db_manager.close_all()
        try:
            _copy_database(path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False, f"Restore failed: {exc}"
        init_database()
        log_operation("RESTORE", None, f"Restored database from {path}")
        return True, f"Database restored from {os.path.basename(path)}. A safety backup was saved to {safety}."


class AutoBackupScheduler:
    """Runs create_backup() periodically in a background daemon thread."""

    def __init__(self, interval=BACKUP_INTERVAL_SECONDS):
        self.interval = interval
        self._stop_event = threading.Event()
        self._thread = None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.is_running():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="auto-backup", daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop_event.wait(self.interval):
            data_service.create_backup()

    def stop(self):
        self._stop_event.set()


data_service = DataService()
auto_backup_scheduler = AutoBackupScheduler()
