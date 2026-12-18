"""Book catalogue management: CRUD, search, stock rules and import/export."""
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError
from utils.file_io import pick_field, read_records, write_records
from utils.logger import log_operation
from utils.validators import validator

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]
SEARCH_COLUMNS = {"author": "Auth", "category": "Category", "id": "BookId", "publisher": "Publisher"}
OPTIONAL_FIELDS = {"Category", "Publisher", "PublishTime"}
UPDATABLE_CHECKS = {
    "BookName": validator.validate_book_name,
    "Auth": validator.validate_author,
    "Category": validator.validate_category,
    "Publisher": validator.validate_publisher,
    "PublishTime": validator.validate_optional_date,
    "NumStorage": validator.validate_stock,
}


def _norm(value):
    return "" if value is None else str(value).strip()


def _operator():
    return auth_service.student_id() or "system"


class BookService:
    def get_book_by_id(self, book_id):
        bid = _norm(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_books(self, criterion, keyword):
        """criterion: 'title' (fuzzy), 'author', 'category', 'id', 'publisher' (exact)."""
        kw = _norm(keyword)
        if not kw:
            return []
        if criterion == "title":
            escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            return db_manager.execute_query(
                "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                (f"%{escaped}%",))
        column = SEARCH_COLUMNS.get(criterion)
        if column is None:
            return []
        return db_manager.execute_query(
            f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName", (kw,))

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name, bid, author = _norm(book_name), _norm(book_id), _norm(auth)
        cat, pub, pt = _norm(category), _norm(publisher), _norm(publish_time)
        for ok, msg in (validator.validate_book_name(name),
                        validator.validate_book_id(bid),
                        validator.validate_author(author),
                        validator.validate_category(cat),
                        validator.validate_publisher(pub),
                        validator.validate_optional_date(pt)):
            if not ok:
                return False, msg
        raw_stock = "0" if num_storage is None or _norm(num_storage) == "" else _norm(num_storage)
        ok, msg = validator.validate_stock(raw_stock)
        if not ok:
            return False, msg
        stock = int(raw_stock)
        if self.get_book_by_id(bid) is not None:
            return False, (f"Book ID '{bid}' already exists. "
                           f"Use the update function to change its information or stock.")
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pt or None, stock, stock))
        except DatabaseError as exc:
            return False, f"Failed to add book: {exc}"
        log_operation("add_book", _operator(), f"Added book {bid} '{name}' with {stock} copies")
        return True, f"Book '{name}' (ID {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, updates):
        bid = _norm(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        clean = {}
        for field, value in (updates or {}).items():
            if field not in UPDATABLE_CHECKS:
                continue
            text = _norm(value)
            ok, msg = UPDATABLE_CHECKS[field](text)
            if not ok:
                return False, msg
            if field in OPTIONAL_FIELDS:
                clean[field] = text or None
            elif field == "NumStorage":
                clean[field] = int(text)
            else:
                clean[field] = text
        if not clean:
            return False, "No valid changes were provided."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                current = rows[0]
                if "NumStorage" in clean:
                    new_total = clean["NumStorage"]
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than {on_loan} (copies currently on loan)."
                    if new_total < current["NumBookinged"]:
                        return False, (f"Stock cannot be lower than {current['NumBookinged']} "
                                       f"(current reservations).")
                    clean["NumCanBorrow"] = new_total - on_loan
                assignments = [f"{field} = ?" for field in clean]
                tx.update(f"UPDATE book SET {', '.join(assignments)}, "
                          f"UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                          tuple(list(clean.values()) + [bid]))
        except DatabaseError as exc:
            return False, f"Update failed: {exc}"
        log_operation("update_book", _operator(), f"Updated book {bid}: {', '.join(clean)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        bid = _norm(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as tx:
                loans = tx.query("SELECT COUNT(*) AS c FROM user_book "
                                 "WHERE BookId = ? AND BorrowState = 1", (bid,))[0]["c"]
                if loans:
                    return False, f"Cannot delete: {loans} copy/copies are currently on loan."
                queued = tx.query("SELECT COUNT(*) AS c FROM user_book "
                                  "WHERE BookId = ? AND BookingState > 0", (bid,))[0]["c"]
                if queued:
                    return False, f"Cannot delete: the book has {queued} active reservation(s)."
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, f"Deletion failed: {exc}"
        log_operation("delete_book", _operator(), f"Deleted book {bid}")
        return True, f"Book {bid} deleted successfully."

    def get_insufficient_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    def import_books(self, path):
        records = read_records(path)
        if records is None:
            return False, "Import failed: the file could not be read."
        added, errors = 0, []
        for index, rec in enumerate(records, start=1):
            ok, msg = self.add_book(
                pick_field(rec, "BookName", "title", "name"),
                pick_field(rec, "BookId", "book_id", "id", "isbn"),
                pick_field(rec, "Auth", "author"),
                pick_field(rec, "Category", "category"),
                pick_field(rec, "Publisher", "publisher"),
                pick_field(rec, "PublishTime", "publish_time", "publication_time"),
                pick_field(rec, "NumStorage", "stock", "num_storage", "quantity"),
            )
            if ok:
                added += 1
            else:
                errors.append(f"Record {index}: {msg}")
        summary = f"Import finished: {added} added, {len(errors)} skipped."
        if errors:
            summary += " First problems: " + "; ".join(errors[:5])
        log_operation("import_books", _operator(), f"Imported from {path}: {added} added")
        return True, summary

    def export_books(self, path):
        records = self.get_all_books()
        if write_records(path, BOOK_EXPORT_FIELDS, records):
            log_operation("export_books", _operator(), f"Exported {len(records)} books to {path}")
            return True, f"Exported {len(records)} book(s) to {path}."
        return False, "Export failed. See the messages above."


book_service = BookService()
