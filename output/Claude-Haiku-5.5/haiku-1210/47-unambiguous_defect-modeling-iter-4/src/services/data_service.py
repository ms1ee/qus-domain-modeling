"""Import/export, backup/restore and automatic backup scheduling."""
import csv
import datetime
import glob
import json
import os
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS, MAX_BACKUPS_KEPT, ensure_directories
from services.book_service import book_service, current_actor
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
REQUIRED_TABLES = {"user", "book", "user_book"}


def _timestamp() -> str:
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _ensure_parent(path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _normalize_record(item: dict) -> dict:
    result = {}
    for key, value in item.items():
        if key is None:
            continue
        clean_key = str(key).strip().lower().replace("_", "").replace(" ", "")
        result[clean_key] = "" if value is None else str(value).strip()
    return result


def _pick(record: dict, *names) -> str:
    for name in names:
        value = record.get(name)
        if value:
            return value
    return ""


def _is_true(text) -> bool:
    return str(text).strip().lower() in ("1", "true", "yes", "y")


def _load_records(path: str) -> list:
    """Read JSON or CSV records. Raises ValueError for unsupported or malformed content."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if isinstance(payload, dict):
            for key in ("users", "books", "records", "data"):
                if isinstance(payload.get(key), list):
                    payload = payload[key]
                    break
        if not isinstance(payload, list):
            raise ValueError("the JSON file must contain a list of records.")
        return [_normalize_record(item) for item in payload if isinstance(item, dict)]
    if ext == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return [_normalize_record(row) for row in csv.DictReader(handle)]
    raise ValueError("unsupported file type. Use a .json or .csv file.")


def _summary(kind: str, created: int, errors: list) -> str:
    lines = [f"Imported {created} {kind}(s). Skipped or failed: {len(errors)}."]
    lines += [f"  - {error}" for error in errors[:5]]
    if len(errors) > 5:
        lines.append(f"  ... and {len(errors) - 5} more")
    return "\n".join(lines)


class DataService:
    # ----- export ---------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user accounts as CSV (password hashes are intentionally excluded)."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
            )
            target = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_timestamp()}.csv")
            _ensure_parent(target)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        except (DatabaseError, OSError) as exc:
            log_error("export_users", str(exc))
            return None
        log_operation("export_users", current_actor(), f"file={target} rows={len(rows)}")
        return target

    def export_books_json(self, path=None):
        """Export the book catalogue as JSON."""
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
            target = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_timestamp()}.json")
            _ensure_parent(target)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
        except (DatabaseError, OSError) as exc:
            log_error("export_books", str(exc))
            return None
        log_operation("export_books", current_actor(), f"file={target} rows={len(rows)}")
        return target

    # ----- import ---------------------------------------------------------
    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plaintext and get hashed."""
        try:
            records = _load_records(path)
        except FileNotFoundError:
            return False, "File not found."
        except PermissionError:
            return False, "Permission denied when reading the file."
        except (ValueError, UnicodeDecodeError) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            return False, f"File error: {exc}"
        created, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "studentid", "studentno")
            ok, message = user_service.register_user(
                sid, _pick(record, "name"), _pick(record, "password"), _pick(record, "tel", "contact") or None
            )
            if not ok:
                errors.append(f"record {index} ({sid or 'no ID'}): {message}")
                continue
            created += 1
            if _is_true(_pick(record, "isadmin", "is_admin")):
                user_service.set_user_role(sid, True)
        log_operation("import_users", current_actor(), f"file={path} created={created}")
        return created > 0, _summary("user", created, errors)

    def import_books(self, path):
        """Import books from JSON or CSV. Existing book IDs are skipped."""
        try:
            records = _load_records(path)
        except FileNotFoundError:
            return False, "File not found."
        except PermissionError:
            return False, "Permission denied when reading the file."
        except (ValueError, UnicodeDecodeError) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            return False, f"File error: {exc}"
        created, errors = 0, []
        for index, record in enumerate(records, start=1):
            bid = _pick(record, "bookid", "isbn")
            ok, message = book_service.add_book(
                book_name=_pick(record, "bookname", "title"),
                book_id=bid,
                auth=_pick(record, "auth", "author"),
                category=_pick(record, "category") or None,
                publisher=_pick(record, "publisher") or None,
                publish_time=_pick(record, "publishtime", "pubtime") or None,
                num_storage=_pick(record, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                created += 1
            else:
                errors.append(f"record {index} ({bid or 'no ID'}): {message}")
        log_operation("import_books", current_actor(), f"file={path} created={created}")
        return created > 0, _summary("book", created, errors)

    # ----- backup and recovery -------------------------------------------
    def backup_database(self, dest_dir=None):
        """Copy the live database to a timestamped backup file. Returns the path or None."""
        target_dir = dest_dir or FILE_PATHS["backup_dir"]
        try:
            ensure_directories()
            os.makedirs(target_dir, exist_ok=True)
            target = os.path.join(target_dir, f"library_backup_{_timestamp()}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            destination = sqlite3.connect(target)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            self._prune_backups(target_dir)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        log_system_event("backup", target)
        return target

    @staticmethod
    def _prune_backups(directory: str) -> None:
        files = sorted(glob.glob(os.path.join(directory, "library_backup_*.db")), key=os.path.getmtime)
        for old in files[:-MAX_BACKUPS_KEPT] if len(files) > MAX_BACKUPS_KEPT else []:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("backup_prune", str(exc))

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns (success, message)."""
        path = (backup_path or "").strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
            if not REQUIRED_TABLES <= tables:
                return False, "The file is not a valid library backup."
            self.backup_database()  # safety copy of the current data
            source = sqlite3.connect(path)
            destination = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}"
        log_operation("restore", current_actor(), f"source={path}")
        return True, "Database restored successfully from the backup."


class AutoBackupScheduler:
    """Runs a backup at startup and then periodically in a background daemon thread."""

    def __init__(self, interval_hours: float):
        self.interval_seconds = interval_hours * 3600
        self._stop_event = threading.Event()
        self._thread = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        data_service.backup_database()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="auto-backup", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop_event.wait(self.interval_seconds):
            data_service.backup_database()

    def stop(self) -> None:
        self._stop_event.set()


data_service = DataService()
auto_backup_scheduler = AutoBackupScheduler(AUTO_BACKUP_INTERVAL_HOURS)
