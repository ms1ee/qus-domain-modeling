"""Book management: CRUD, search, low-stock queries, import and export."""

import os
from datetime import datetime

from config.settings import FILE_PATHS, LOW_STOCK_THRESHOLD
from models.book import Book
from services.auth_service import current_operator
from utils.database import DB_ERROR_MESSAGE, BusinessRuleError, db_manager, safe_operation
from utils.file_io import load_records, write_csv, write_json
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


UPDATABLE_FIELDS = {
    "book_name": ("BookName", validator.validate_book_name),
    "author": ("Auth", validator.validate_author),
    "category": ("Category", validator.validate_category),
    "publisher": ("Publisher", validator.validate_publisher),
    "publish_time": ("PublishTime", validator.validate_optional_date),
    "num_storage": ("NumStorage", validator.validate_non_negative_int),
}

EXACT_SEARCH_COLUMNS = {
    "author": "Auth",
    "category": "Category",
    "book_id": "BookId",
    "publisher": "Publisher",
}

EXPORT_FIELDS = [
    "book_name", "book_id", "author", "category", "publisher",
    "publish_time", "num_storage", "num_can_borrow", "num_booked",
]


class BookService:
    def get_book_by_id(self, book_id) -> Book | None:
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list[Book]:
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM book")
        return int(rows[0]["total"]) if rows else 0

    def search_books(self, field: str, keyword) -> list[Book]:
        """Search by 'title' (fuzzy), or by 'author', 'category', 'book_id', 'publisher' (exact)."""
        kw = _clean(keyword)
        if not kw or len(kw) > 100:
            return []
        if field == "title":
            sql = "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookId"
            params = (f"%{_escape_like(kw)}%",)
        elif field in EXACT_SEARCH_COLUMNS:
            sql = f"SELECT * FROM book WHERE {EXACT_SEARCH_COLUMNS[field]} = ? ORDER BY BookId"
            params = (kw,)
        else:
            return []
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list[Book]:
        rows = db_manager.execute_query(
            "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )
        return [Book.from_row(row) for row in rows]

    @safe_operation("add_book", (False, DB_ERROR_MESSAGE))
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> tuple[bool, str]:
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        stock_raw = 0 if _clean(num_storage) is None else num_storage
        for ok, msg in (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(stock_raw),
        ):
            if not ok:
                return False, msg
        stock = int(str(stock_raw).strip())
        with db_manager.transaction() as conn:
            if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is not None:
                raise BusinessRuleError(f"Book ID '{bid}' already exists.")
            conn.execute(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, category, publisher, publish_time, stock, stock),
            )
        log_operation("ADD_BOOK", current_operator(), f"book={bid} stock={stock}")
        return True, f"Book '{name}' ({bid}) was added with {stock} copies."

    @safe_operation("update_book", (False, DB_ERROR_MESSAGE))
    def update_book(self, book_id, **changes) -> tuple[bool, str]:
        bid = _clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        if not changes:
            return False, "No changes were provided."
        assignments: list[str] = []
        params: list = []
        new_storage = None
        for field, raw in changes.items():
            if field not in UPDATABLE_FIELDS:
                return False, f"Field '{field}' cannot be updated."
            column, check = UPDATABLE_FIELDS[field]
            if field == "num_storage":
                ok, msg = check(raw)
            else:
                ok, msg = check(_clean(raw))
            if not ok:
                return False, msg
            if field == "num_storage":
                new_storage = int(str(raw).strip())
                value = new_storage
            else:
                value = _clean(raw)
            assignments.append(f"{column} = ?")
            params.append(value)
        with db_manager.transaction() as conn:
            row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            if new_storage is not None:
                stored = int(row["NumStorage"] or 0)
                available = int(row["NumCanBorrow"] or 0)
                booked = int(row["NumBookinged"] or 0)
                on_loan = stored - available
                if new_storage < on_loan:
                    raise BusinessRuleError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                if new_storage < booked:
                    raise BusinessRuleError(f"Stock cannot be lower than the {booked} active reservation(s).")
                assignments.append("NumCanBorrow = ?")
                params.append(new_storage - on_loan)
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            conn.execute(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                (*params, bid),
            )
        log_operation("UPDATE_BOOK", current_operator(), f"book={bid} fields={','.join(changes.keys())}")
        return True, "Book information updated successfully."

    @safe_operation("delete_book", (False, DB_ERROR_MESSAGE))
    def delete_book(self, book_id) -> tuple[bool, str]:
        bid = _clean(book_id) or ""
        with db_manager.transaction() as conn:
            if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            active = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                "AND (BorrowState = 1 OR (BookingState > 0 AND ReturnTime IS NULL))",
                (bid,),
            ).fetchone()["c"]
            if active:
                raise BusinessRuleError(
                    f"Book cannot be deleted: {active} active loan(s) or reservation(s) exist."
                )
            conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("DELETE_BOOK", current_operator(), f"deleted book={bid}")
        return True, f"Book '{bid}' was deleted."

    @safe_operation("import_books", (False, DB_ERROR_MESSAGE))
    def import_books(self, file_path) -> tuple[bool, str]:
        try:
            records = load_records(file_path)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Could not read '{file_path}': {exc}"
        imported = 0
        errors: list[str] = []
        for index, record in enumerate(records, start=1):
            ok, msg = self.add_book(
                book_name=record.get("book_name"),
                book_id=record.get("book_id"),
                auth=record.get("author"),
                category=record.get("category"),
                publisher=record.get("publisher"),
                publish_time=record.get("publish_time"),
                num_storage=record.get("num_storage"),
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {msg}")
        summary = f"Imported {imported} book(s), skipped {len(errors)}."
        if errors:
            summary += " First issues: " + "; ".join(errors[:5])
        log_operation("IMPORT_BOOKS", current_operator(), summary)
        return True, summary

    def export_books(self, file_path=None) -> tuple[bool, str]:
        """Export books as JSON (default) or CSV depending on the file extension."""
        books = self.get_all_books()
        records = [book.to_export_dict() for book in books]
        if file_path:
            path = file_path
        else:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["export_dir"], f"books_{stamp}.json")
        try:
            if os.path.splitext(path)[1].lower() == ".csv":
                write_csv(path, records, EXPORT_FIELDS)
            else:
                write_json(path, records)
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, f"Could not write file '{path}': {exc.strerror or exc}"
        log_operation("EXPORT_BOOKS", current_operator(), f"{len(records)} books to {path}")
        return True, f"Exported {len(records)} book(s) to {path}."


book_service = BookService()
