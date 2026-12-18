"""Import/export of users and books, and database backup and recovery."""
import csv
import json
import os
import threading
from datetime import datetime

from config import settings
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

BOOK_FIELDS = ("BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage")
USER_EXPORT_FIELDS = ("StudentId", "Name", "IsAdmin", "tel", "CreateTime")

BOOK_ALIASES = {
    "BookName": ("BookName", "book_name", "title"),
    "BookId": ("BookId", "book_id", "id"),
    "Auth": ("Auth", "auth", "author"),
    "Category": ("Category", "category"),
    "Publisher": ("Publisher", "publisher"),
    "PublishTime": ("PublishTime", "publish_time", "publication_date"),
    "NumStorage": ("NumStorage", "num_storage", "stock", "stock_quantity"),
}
USER_ALIASES = {
    "StudentId": ("StudentId", "student_id", "id"),
    "Name": ("Name", "name"),
    "Password": ("Password", "password"),
    "tel": ("tel", "Tel", "contact", "phone"),
    "IsAdmin": ("IsAdmin", "is_admin", "admin"),
}


def _pick(record, aliases):
    for key in aliases:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _describe_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "file or folder not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return str(exc) or exc.__class__.__name__


def _ensure_parent(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _actor():
    user = auth_service.current_user
    return user.student_id if user else "system"


def _load_records(path):
    """Read records from a JSON or CSV file. Raises OSError or ValueError on problems."""
    lower = path.lower()
    if lower.endswith(".json"):
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            lists = [value for value in data.values() if isinstance(value, list)]
            if not lists:
                raise ValueError("the JSON object does not contain a list of records")
            data = lists[0]
        if not isinstance(data, list):
            raise ValueError("the JSON content must be a list of records")
        return [item for item in data if isinstance(item, dict)]
    if lower.endswith(".csv"):
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("unsupported file type; use a .json or .csv file")


class DataService:
    def __init__(self):
        self._timer = None
        self._interval_seconds = settings.AUTO_BACKUP_INTERVAL_HOURS * 3600

    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path):
        try:
            users = user_service.get_all_users()
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.student_id,
                        "Name": user.name,
                        "IsAdmin": user.is_admin,
                        "tel": user.tel or "",
                        "CreateTime": user.create_time or "",
                    })
            log_operation("EXPORT_USERS", _actor(), f"{len(users)} users to {path}")
            return True, f"Exported {len(users)} user(s) to {path}. Passwords are not exported."
        except (OSError, DatabaseError) as exc:
            log_error("export_users", str(exc))
            return False, f"Export failed: {_describe_error(exc)}."

    def export_books(self, path):
        lower = path.lower()
        if not (lower.endswith(".json") or lower.endswith(".csv")):
            return False, "The export file must end with .json or .csv."
        try:
            books = book_service.get_all_books()
            records = [{
                "BookName": b.book_name,
                "BookId": b.book_id,
                "Auth": b.auth,
                "Category": b.category or "",
                "Publisher": b.publisher or "",
                "PublishTime": b.publish_time or "",
                "NumStorage": b.num_storage,
            } for b in books]
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                if lower.endswith(".json"):
                    json.dump(records, handle, ensure_ascii=False, indent=2)
                else:
                    writer = csv.DictWriter(handle, fieldnames=BOOK_FIELDS)
                    writer.writeheader()
                    writer.writerows(records)
            log_operation("EXPORT_BOOKS", _actor(), f"{len(records)} books to {path}")
            return True, f"Exported {len(records)} book(s) to {path}."
        except (OSError, DatabaseError) as exc:
            log_error("export_books", str(exc))
            return False, f"Export failed: {_describe_error(exc)}."

    # ----- import ----------------------------------------------------------
    def import_books(self, path):
        try:
            records = _load_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Import failed: {_describe_error(exc)}."
        added = 0
        failures = []
        for index, record in enumerate(records, start=1):
            values = {field: _pick(record, aliases) for field, aliases in BOOK_ALIASES.items()}
            ok, message = book_service.add_book(
                values["BookName"], values["BookId"], values["Auth"],
                values["Category"] or None, values["Publisher"] or None,
                values["PublishTime"] or None, values["NumStorage"] or 0)
            if ok:
                added += 1
            else:
                failures.append(f"record {index} ({values['BookId'] or 'no ID'}): {message}")
        log_operation("IMPORT_BOOKS", _actor(), f"{path}: added={added}, failed={len(failures)}")
        return True, self._import_summary("book", len(records), added, failures)

    def import_users(self, path):
        try:
            records = _load_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Import failed: {_describe_error(exc)}."
        added = 0
        failures = []
        for index, record in enumerate(records, start=1):
            values = {field: _pick(record, aliases) for field, aliases in USER_ALIASES.items()}
            ok, message = user_service.register_user(
                values["StudentId"], values["Name"], values["Password"], values["tel"] or None)
            if ok:
                added += 1
                if values["IsAdmin"].lower() in ("1", "true", "yes", "y"):
                    user_service.set_user_role(values["StudentId"], True)
            else:
                failures.append(f"record {index} ({values['StudentId'] or 'no ID'}): {message}")
        log_operation("IMPORT_USERS", _actor(), f"{path}: added={added}, failed={len(failures)}")
        return True, self._import_summary("user", len(records), added, failures)

    @staticmethod
    def _import_summary(kind, total, added, failures):
        lines = [f"Import finished: {added} of {total} {kind} record(s) imported."]
        for failure in failures[:5]:
            lines.append(f"  - {failure}")
        if len(failures) > 5:
            lines.append(f"  ... and {len(failures) - 5} more problem(s) (see logs/system.log).")
        return "\n".join(lines)

    # ----- backup and recovery ----------------------------------------------
    def backup_database(self):
        try:
            os.makedirs(settings.FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(settings.FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            db_manager.copy_to(target)
            log_operation("BACKUP", _actor(), target)
            return True, f"Backup created: {target}"
        except (OSError, DatabaseError) as exc:
            log_error("backup", str(exc))
            return False, f"Backup failed: {_describe_error(exc)}."

    def restore_database(self, path):
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            db_manager.restore_from(path)
        except (OSError, DatabaseError) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {_describe_error(exc)}."
        log_operation("RESTORE", _actor(), f"restored from {path}")
        return True, f"Database restored from {path}."

    def list_backups(self):
        folder = settings.FILE_PATHS["backup_dir"]
        try:
            names = [n for n in os.listdir(folder)
                     if n.startswith("library_backup_") and n.endswith((".db", ".sql"))]
        except OSError:
            return []
        return sorted((os.path.join(folder, n) for n in names), reverse=True)

    def start_auto_backup(self, interval_hours=None):
        """Start periodic background backups (daemon timer)."""
        if interval_hours:
            self._interval_seconds = interval_hours * 3600
        self._schedule()
        log_system_event("AUTO_BACKUP", f"scheduled every {self._interval_seconds // 3600} hour(s)")

    def stop_auto_backup(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _schedule(self):
        self._timer = threading.Timer(self._interval_seconds, self._run_auto_backup)
        self._timer.daemon = True
        self._timer.start()

    def _run_auto_backup(self):
        ok, message = self.backup_database()
        log_system_event("AUTO_BACKUP", message)
        self._schedule()


data_service = DataService()
