"""Book catalogue management: CRUD, multi-condition search, low-stock queries, import/export."""
from config import settings
from models.entities import Book
from utils import file_io
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation, log_error
from utils.validators import validator


def _opt(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business logic for book records and inventory fields."""

    UPDATABLE_FIELDS = ("book_name", "author", "category", "publisher", "publish_time", "num_storage")
    _COLUMNS = {
        "book_name": "BookName",
        "author": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
    }

    def _clean_book_fields(self, book_name, book_id, author, category, publisher, publish_time, num_storage):
        """Validate and normalise all book fields. Returns (ok, error, cleaned_dict)."""
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock("0" if num_storage in (None, "") else str(num_storage)),
        ]
        for ok, error in checks:
            if not ok:
                return False, error, None
        stock = int("0" if num_storage in (None, "") else str(num_storage).strip())
        cleaned = {
            "book_name": _opt(book_name),
            "book_id": _opt(book_id),
            "author": _opt(author),
            "category": _opt(category),
            "publisher": _opt(publisher),
            "publish_time": _opt(publish_time),
            "num_storage": stock,
        }
        return True, "", cleaned

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        ok, error, data = self._clean_book_fields(book_name, book_id, auth, category, publisher,
                                                  publish_time, num_storage)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if db_manager.tx_query(conn, "SELECT BookId FROM book WHERE BookId = ?", (data["book_id"],)):
                    return False, (f"Book ID '{data['book_id']}' already exists. "
                                   "Use 'Update book' to modify the existing record.")
                db_manager.tx_update(
                    conn,
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (data["book_name"], data["book_id"], data["author"], data["category"],
                     data["publisher"], data["publish_time"], data["num_storage"], data["num_storage"]),
                )
        except DatabaseError as exc:
            return False, f"Could not add the book: {exc}"
        log_operation("add_book", None, f"Added book {data['book_id']} '{data['book_name']}' x{data['num_storage']}")
        return True, (f"Book '{data['book_name']}' (ID: {data['book_id']}) added successfully "
                      f"with {data['num_storage']} copies.")

    def get_book_by_id(self, book_id):
        bid = _opt(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return [Book.from_row(row) for row in db_manager.execute_query("SELECT * FROM book ORDER BY BookId")]

    def update_book(self, book_id, **fields):
        """Update selected fields. Stock changes keep NumCanBorrow consistent with active loans."""
        bid = _opt(book_id)
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        if not fields:
            return False, "No changes were specified."
        unknown = set(fields) - set(self.UPDATABLE_FIELDS)
        if unknown:
            return False, f"Unsupported fields: {', '.join(sorted(unknown))}."
        cleaned = {}
        for key, value in fields.items():
            if key == "book_name":
                ok, error = validator.validate_book_name(value)
            elif key == "author":
                ok, error = validator.validate_author(value)
            elif key == "category":
                ok, error = validator.validate_category(value)
            elif key == "publisher":
                ok, error = validator.validate_publisher(value)
            elif key == "publish_time":
                ok, error = validator.validate_optional_date(value)
            else:
                ok, error = validator.validate_stock(str(value))
            if not ok:
                return False, error
            cleaned[key] = int(value) if key == "num_storage" else _opt(value)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(
                    conn, "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                current = rows[0]
                assignments, params = [], []
                for key, value in cleaned.items():
                    if key == "num_storage":
                        loans = int(current["NumStorage"]) - int(current["NumCanBorrow"])
                        if value < loans:
                            return False, f"Cannot reduce stock to {value}: {loans} copies are currently on loan."
                        if value < int(current["NumBookinged"]):
                            return False, "Cannot reduce stock below the number of pending reservations."
                        assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [value, value - loans]
                    else:
                        assignments.append(f"{self._COLUMNS[key]} = ?")
                        params.append(value)
                db_manager.tx_update(conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                                     tuple(params) + (bid,))
        except DatabaseError as exc:
            return False, f"Update failed: {exc}"
        log_operation("update_book", None, f"Updated {bid}: {', '.join(sorted(cleaned))}")
        return True, f"Book '{bid}' updated successfully. Changed: {', '.join(sorted(cleaned))}."

    def delete_book(self, book_id):
        """Delete a book only when no copy is on loan and no reservation is pending."""
        bid = _opt(book_id)
        if not bid:
            return False, "Book ID is required."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                counts = db_manager.tx_query(
                    conn,
                    "SELECT COALESCE(SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END), 0) AS on_loan, "
                    "COALESCE(SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END), 0) AS reserved "
                    "FROM user_book WHERE BookId = ?",
                    (bid,),
                )[0]
                if counts["on_loan"]:
                    return False, f"Cannot delete: {counts['on_loan']} copy(ies) are currently on loan."
                if counts["reserved"]:
                    return False, f"Cannot delete: {counts['reserved']} reservation(s) are pending."
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, f"Deletion failed: {exc}"
        log_operation("delete_book", None, f"Deleted book {bid}")
        return True, f"Book '{bid}' ('{rows[0]['BookName']}') has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a partial match; other fields are exact matches."""
        conditions, params = [], []
        if _opt(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_opt(title))}%")
        if _opt(author):
            conditions.append("Auth = ?")
            params.append(_opt(author))
        if _opt(category):
            conditions.append("Category = ?")
            params.append(_opt(category))
        if _opt(book_id):
            conditions.append("BookId = ?")
            params.append(_opt(book_id))
        if _opt(publisher):
            conditions.append("Publisher = ?")
            params.append(_opt(publisher))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, tuple(params))]

    def get_low_stock_books(self, threshold=None):
        limit = settings.LOW_STOCK_THRESHOLD if threshold is None else threshold
        rows = db_manager.execute_query(
            "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName", (limit,))
        return [Book.from_row(row) for row in rows]

    def export_books_json(self, file_path=None):
        """Export all books to JSON. Returns the file path or None on failure."""
        try:
            books = self.get_all_books()
            path = file_path or file_io.default_export_path("books", "json")
            data = [{
                "book_id": b.book_id,
                "book_name": b.book_name,
                "author": b.author,
                "category": b.category,
                "publisher": b.publisher,
                "publish_time": b.publish_time,
                "num_storage": b.num_storage,
                "num_can_borrow": b.num_can_borrow,
                "num_booked": b.num_booked,
            } for b in books]
            file_io.write_json(path, data)
            log_operation("export_books", None, f"Exported {len(data)} books to {path}")
            return path
        except (OSError, DatabaseError) as exc:
            log_error("export_books", str(exc))
            return None

    def import_books(self, file_path):
        """Import books from JSON or CSV. Existing book IDs are skipped. Returns (success, summary)."""
        try:
            records = file_io.load_records(file_path)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Cannot read the file: {exc}"
        if not records:
            return False, "The file contains no records."
        created = skipped = failed = 0
        for record in records:
            book_id = file_io.pick(record, "book_id", "BookId", "bookId", "isbn", "id")
            name = file_io.pick(record, "book_name", "BookName", "bookName", "title")
            author = file_io.pick(record, "author", "Auth", "auth")
            category = file_io.pick(record, "category", "Category")
            publisher = file_io.pick(record, "publisher", "Publisher")
            publish_time = file_io.pick(record, "publish_time", "PublishTime", "publishTime")
            stock = file_io.pick(record, "num_storage", "NumStorage", "numStorage", "stock", default=0)
            if book_id is None or name is None or author is None:
                failed += 1
                continue
            ok, message = self.add_book(str(name), str(book_id), str(author),
                                        None if category is None else str(category),
                                        None if publisher is None else str(publisher),
                                        None if publish_time is None else str(publish_time),
                                        str(stock))
            if ok:
                created += 1
            elif "already exists" in message:
                skipped += 1
            else:
                failed += 1
        log_operation("import_books", None, f"created={created} skipped={skipped} failed={failed}")
        return True, f"Import finished: {created} created, {skipped} skipped (already exist), {failed} failed."


book_service = BookService()
