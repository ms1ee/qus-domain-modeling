"""Import and export of user and book data (JSON and CSV)."""
import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]


def _norm_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record, *names):
    """Return the first matching field value (case/underscore-insensitive) as a stripped string."""
    lookup = {_norm_key(k): v for k, v in record.items() if k is not None}
    for name in names:
        value = lookup.get(_norm_key(name))
        if value is not None:
            return str(value).strip()
    return None


def _default_export_path(prefix):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}")


class DataIOService:
    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        target = path or _default_export_path("users") + ".csv"
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow({k: user.get(k) for k in USER_EXPORT_FIELDS})
            log_operation("export users", None, f"{len(users)} users -> {target}")
            return True, f"Exported {len(users)} user(s) to {target}."
        except (OSError, csv.Error) as exc:
            log_error("export users", str(exc))
            return False, f"Export failed: {exc}"

    def export_books_json(self, path=None):
        target = path or _default_export_path("books") + ".json"
        try:
            books = book_service.get_all_books()
            data = [{k: b.get(k) for k in BOOK_EXPORT_FIELDS} for b in books]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2, default=str)
            log_operation("export books", None, f"{len(data)} books -> {target}")
            return True, f"Exported {len(data)} book(s) to {target}."
        except (OSError, TypeError, ValueError) as exc:
            log_error("export books", str(exc))
            return False, f"Export failed: {exc}"

    # ----- import ----------------------------------------------------------
    @staticmethod
    def _load_records(path):
        """Return (records, error_message). Supports .json and .csv files."""
        if not path:
            return None, "No file path was given."
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, "r", encoding="utf-8-sig") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    lists = [v for v in data.values() if isinstance(v, list)]
                    data = lists[0] if lists else [data]
            elif ext == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as fh:
                    data = list(csv.DictReader(fh))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except (json.JSONDecodeError, csv.Error, UnicodeDecodeError, OSError) as exc:
            return None, f"Could not read the file: {exc}"
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            return None, "The file must contain a list of records (objects)."
        return data, ""

    def import_books(self, path):
        records, err = self._load_records(path)
        if err:
            log_error("import books", err)
            return False, err
        added, problems = 0, []
        for idx, rec in enumerate(records, start=1):
            bid = _pick(rec, "BookId", "book_id", "isbn", "id") or ""
            ok, msg = book_service.add_book(
                _pick(rec, "BookName", "book_name", "title", "name") or "",
                bid,
                _pick(rec, "Auth", "author") or "",
                _pick(rec, "Category") or None,
                _pick(rec, "Publisher") or None,
                _pick(rec, "PublishTime", "publish_time", "publication_time") or None,
                _pick(rec, "NumStorage", "stock", "stock_quantity") or "0",
            )
            if ok:
                added += 1
            else:
                problems.append(f"record {idx} ({bid or 'no ID'}): {msg}")
        log_operation("import books", None, f"added={added}, skipped={len(problems)}")
        message = f"Imported {added} book(s); skipped {len(problems)} record(s)."
        for line in problems[:5]:
            message += f"\n  - {line}"
        if len(problems) > 5:
            message += f"\n  ... and {len(problems) - 5} more."
        return True, message

    def import_users(self, path):
        records, err = self._load_records(path)
        if err:
            log_error("import users", err)
            return False, err
        added, problems = 0, []
        for idx, rec in enumerate(records, start=1):
            sid = _pick(rec, "StudentId", "student_id", "id") or ""
            password = _pick(rec, "Password", "password")
            if not password:
                problems.append(f"record {idx} ({sid or 'no ID'}): missing password")
                continue
            is_admin_raw = (_pick(rec, "IsAdmin", "is_admin") or "0").lower()
            is_admin = is_admin_raw in ("1", "true", "yes", "y")
            pw_is_hash = bool(re.fullmatch(r"[0-9a-fA-F]{32}", password))
            ok, msg = user_service.create_user(
                sid,
                _pick(rec, "Name", "name") or "",
                password,
                _pick(rec, "tel", "contact", "phone") or None,
                is_admin,
                password_is_hash=pw_is_hash,
            )
            if ok:
                added += 1
            else:
                problems.append(f"record {idx} ({sid or 'no ID'}): {msg}")
        log_operation("import users", None, f"added={added}, skipped={len(problems)}")
        message = f"Imported {added} user(s); skipped {len(problems)} record(s)."
        for line in problems[:5]:
            message += f"\n  - {line}"
        if len(problems) > 5:
            message += f"\n  ... and {len(problems) - 5} more."
        return True, message


data_io_service = DataIOService()
