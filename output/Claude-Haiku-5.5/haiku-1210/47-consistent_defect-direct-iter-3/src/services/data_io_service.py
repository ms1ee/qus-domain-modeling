"""Batch import and export of users and books in JSON and CSV formats."""
import csv
import json
import os

from config.settings import EXPORT_DIR, ROOT_DIR
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from services.auth_service import auth_service

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _timestamp():
    from datetime import datetime
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _resolve_input(path):
    """Accept absolute paths, paths relative to the working directory, or relative to the project root."""
    if os.path.isfile(path):
        return path
    candidate = os.path.join(ROOT_DIR, path)
    return candidate if os.path.isfile(candidate) else path


def _pick(record, names):
    lowered = {str(key).strip().lower(): value for key, value in record.items()}
    for name in names:
        if name.lower() in lowered:
            value = lowered[name.lower()]
            return None if value is None else str(value).strip()
    return None


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y")


def _load_records(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            data = next((value for value in data.values() if isinstance(value, list)), [])
        if not isinstance(data, list):
            raise ValueError("JSON must contain a list of records.")
        return [item for item in data if isinstance(item, dict)]
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file format. Use .json or .csv.")


def _write_records(path, fields, rows, default_ext):
    root, ext = os.path.splitext(path)
    if not ext:
        path = path + default_ext
        ext = default_ext
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if ext.lower() == ".json":
        with open(path, "w", encoding="utf-8") as handle:
            json.dump([{f: row.get(f) for f in fields} for row in rows], handle, ensure_ascii=False,
                      indent=2, default=str)
    elif ext.lower() == ".csv":
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({f: row.get(f) for f in fields})
    else:
        raise ValueError("Unsupported export format. Use .json or .csv.")
    return path


class DataIOService:
    def export_users(self, path=None):
        """Export users (no password hashes). Default format CSV. Returns (bool, message)."""
        target = path or os.path.join(EXPORT_DIR, f"users_{_timestamp()}.csv")
        try:
            rows = user_service.get_all_users()
            saved = _write_records(target, USER_EXPORT_FIELDS, rows, ".csv")
        except (OSError, ValueError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("DATA_EXPORT", auth_service.actor_id(), f"exported {len(rows)} users to {saved}")
        return True, f"Exported {len(rows)} user(s) to {saved}."

    def export_books(self, path=None):
        """Export books. Default format JSON. Returns (bool, message)."""
        target = path or os.path.join(EXPORT_DIR, f"books_{_timestamp()}.json")
        try:
            rows = book_service.get_all_books()
            saved = _write_records(target, BOOK_EXPORT_FIELDS, rows, ".json")
        except (OSError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("DATA_EXPORT", auth_service.actor_id(), f"exported {len(rows)} books to {saved}")
        return True, f"Exported {len(rows)} book(s) to {saved}."

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plaintext and get hashed."""
        source = _resolve_input(path or "")
        try:
            records = _load_records(source)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, f"Import failed: {exc}"
        added = skipped = 0
        errors = []
        for record in records:
            sid = _pick(record, ["StudentId", "student_id", "id"]) or ""
            name = _pick(record, ["Name", "name"]) or ""
            password = _pick(record, ["Password", "password"]) or ""
            tel = _pick(record, ["tel", "phone", "contact"])
            if not (sid and name and password):
                skipped += 1
                continue
            ok, msg = user_service.register_user(sid, name, password, tel)
            if ok:
                added += 1
                admin_flag = _pick(record, ["IsAdmin", "is_admin", "admin"])
                if admin_flag and _truthy(admin_flag):
                    user_service.set_user_role(sid, True)
            elif "already registered" in msg:
                skipped += 1
            else:
                errors.append(f"{sid or '?'}: {msg}")
        log_operation("DATA_IMPORT", auth_service.actor_id(), f"users from {source}: added={added}")
        return True, _summary("users", added, skipped, errors)

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate book IDs are skipped."""
        source = _resolve_input(path or "")
        try:
            records = _load_records(source)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, f"Import failed: {exc}"
        added = skipped = 0
        errors = []
        for record in records:
            name = _pick(record, ["BookName", "title", "name"]) or ""
            bid = _pick(record, ["BookId", "book_id", "isbn", "id"]) or ""
            auth = _pick(record, ["Auth", "author"]) or ""
            if not (name and bid and auth):
                skipped += 1
                continue
            stock = _pick(record, ["NumStorage", "stock", "stock_quantity"]) or "0"
            ok, msg = book_service.add_book(
                name, bid, auth,
                _pick(record, ["Category", "category"]),
                _pick(record, ["Publisher", "publisher"]),
                _pick(record, ["PublishTime", "publish_time", "publication_date"]),
                stock,
            )
            if ok:
                added += 1
            elif "already exists" in msg:
                skipped += 1
            else:
                errors.append(f"{bid}: {msg}")
        log_operation("DATA_IMPORT", auth_service.actor_id(), f"books from {source}: added={added}")
        return True, _summary("books", added, skipped, errors)


def _summary(kind, added, skipped, errors):
    text = f"Import finished for {kind}: {added} added, {skipped} skipped, {len(errors)} failed."
    if errors:
        text += "\n  First problems: " + "; ".join(errors[:5])
    return text


data_io_service = DataIOService()
