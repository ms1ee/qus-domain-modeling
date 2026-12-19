"""Book management service: CRUD, search, inventory, status and batch import/export."""
from models.entities import Book
from utils.database import BusinessError, DatabaseError, db_manager
from utils.import_export import file_exchange, normalize_record, pick
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    # ----- queries ----------------------------------------------------------
    def _query_books(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        books = self._query_books("SELECT * FROM book WHERE BookId = ?", (bid,))
        return books[0] if books else None

    def get_all_books(self):
        return self._query_books("SELECT * FROM book ORDER BY BookName, BookId")

    def get_book_count(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS value FROM book")
            return int(rows[0]["value"])
        except DatabaseError:
            return 0

    def search_by_title(self, keyword):
        """Fuzzy match: every book whose title contains the keyword."""
        pattern = f"%{_escape_like(str(keyword).strip())}%"
        return self._query_books(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName", (pattern,)
        )

    def search_by_author(self, author):
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (str(author).strip(),))

    def search_by_category(self, category):
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (str(category).strip(),))

    def search_by_publisher(self, publisher):
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (str(publisher).strip(),))

    def get_low_stock_books(self, threshold=3):
        """Books whose stock quantity is below the threshold (returns dict rows)."""
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Detailed status: stock, availability, reservations and current borrowers."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            borrowers = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book.book_id,),
            )
        except DatabaseError:
            borrowers = []
        return {
            "book": book,
            "on_loan": book.num_storage - book.num_can_borrow,
            "available": book.num_can_borrow,
            "reserved": book.num_booking,
            "borrowers": borrowers,
        }

    # ----- commands ---------------------------------------------------------
    def _parse_stock(self, value):
        if value is None or str(value).strip() == "":
            return 0, ""
        ok, message = validator.validate_quantity(value)
        if not ok:
            return None, message
        return int(str(value).strip()), ""

    def _insert_book(self, book_name, bid, auth, category, publisher, publish_time, stock):
        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (book_name.strip(), bid, auth.strip(), _clean(category), _clean(publisher),
             _clean(publish_time), stock, stock),
        )

    def _validate_book_fields(self, book_name, book_id, auth, category, publisher, publish_time):
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
        ]
        if _clean(category) is not None:
            checks.append(validator.validate_category(category))
        if _clean(publisher) is not None:
            checks.append(validator.validate_publisher(publisher))
        if _clean(publish_time) is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, message in checks:
            if not ok:
                return False, message
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        ok, message = self._validate_book_fields(book_name, book_id, auth, category, publisher, publish_time)
        if not ok:
            return False, message
        stock, message = self._parse_stock(num_storage)
        if stock is None:
            return False, message
        bid = book_id.strip()
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            self._insert_book(book_name, bid, auth, category, publisher, publish_time, stock)
        except DatabaseError:
            return False, "Adding the book failed due to a database error."
        log_operation("BOOK_ADD", "admin", f"book {bid} added with {stock} copies")
        return True, f"Book '{book_name.strip()}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update fields that are not None. Empty strings clear optional fields."""
        bid = str(book_id or "").strip()
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if _clean(category) is not None:
            checks.append(validator.validate_category(category))
        if _clean(publisher) is not None:
            checks.append(validator.validate_publisher(publisher))
        if _clean(publish_time) is not None:
            checks.append(validator.validate_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_quantity(num_storage))
        for ok, message in checks:
            if not ok:
                return False, message

        assignments, params = [], []
        if book_name is not None:
            assignments.append("BookName = ?")
            params.append(book_name.strip())
        if auth is not None:
            assignments.append("Auth = ?")
            params.append(auth.strip())
        if category is not None:
            assignments.append("Category = ?")
            params.append(_clean(category))
        if publisher is not None:
            assignments.append("Publisher = ?")
            params.append(_clean(publisher))
        if publish_time is not None:
            assignments.append("PublishTime = ?")
            params.append(_clean(publish_time))

        try:
            with db_manager.transaction() as conn:
                row = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    raise BusinessError("Book not found.")
                if num_storage is not None:
                    total = int(str(num_storage).strip())
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if total < on_loan:
                        raise BusinessError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if total < row["NumBookinged"]:
                        raise BusinessError("Stock cannot be lower than the number of pending reservations.")
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [total, total - on_loan]
                if not assignments:
                    raise BusinessError("Nothing to update.")
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params) + (bid,),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("BOOK_UPDATE", "admin", f"book {bid} updated")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan or reservations are pending."""
        bid = str(book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                row = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    raise BusinessError("Book not found.")
                on_loan = row["NumStorage"] - row["NumCanBorrow"]
                if on_loan > 0:
                    raise BusinessError(f"Cannot delete: {on_loan} copy/copies are still on loan.")
                if row["NumBookinged"] > 0:
                    raise BusinessError("Cannot delete: there are pending reservations for this book.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Delete failed due to a database error."
        log_operation("BOOK_DELETE", "admin", f"book {bid} deleted")
        return True, f"Book '{bid}' has been deleted."

    # ----- import / export --------------------------------------------------
    def export_books(self, path):
        """Export all book data. JSON by default; CSV when the path ends with .csv."""
        fields = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                  "NumStorage", "NumCanBorrow", "NumBookinged"]
        try:
            rows = db_manager.execute_query("SELECT " + ", ".join(fields) + " FROM book ORDER BY BookId")
        except DatabaseError:
            return False, "Export failed due to a database error."
        for row in rows:
            for key, value in row.items():
                if value is None:
                    row[key] = ""
        if file_exchange.write_records(path, rows, fields):
            log_operation("EXPORT_BOOKS", "admin", f"{len(rows)} books exported to {path}")
            return True, f"Exported {len(rows)} book(s) to {path}."
        return False, "Export failed. See the messages above."

    def import_books(self, path):
        """Batch import from JSON or CSV. Duplicate or invalid rows are skipped and reported."""
        raw_records = file_exchange.read_records(path)
        if raw_records is None:
            return False, "Import failed: the file could not be read."
        imported = skipped = 0
        errors = []
        for index, raw in enumerate(raw_records, 1):
            record = normalize_record(raw)
            name = pick(record, "bookname", "title")
            bid = pick(record, "bookid", "id", "isbn")
            auth = pick(record, "auth", "author")
            category = pick(record, "category")
            publisher = pick(record, "publisher")
            publish_time = pick(record, "publishtime", "publicationtime", "publishdate")
            stock_text = pick(record, "numstorage", "stock", "quantity") or "0"
            ok, message = self._validate_book_fields(name, bid, auth, category, publisher, publish_time)
            if not ok:
                errors.append(f"row {index}: {message}")
                continue
            stock, message = self._parse_stock(stock_text)
            if stock is None:
                errors.append(f"row {index}: {message}")
                continue
            if self.get_book_by_id(bid) is not None:
                skipped += 1
                continue
            try:
                self._insert_book(name, bid, auth, category, publisher, publish_time, stock)
                imported += 1
            except DatabaseError:
                errors.append(f"row {index}: database error for book '{bid}'")
        for line in errors[:5]:
            print(f"  Skipped {line}")
        if errors:
            log_error("IMPORT_BOOKS", f"{len(errors)} rows failed in {path}")
        log_operation("IMPORT_BOOKS", "admin", f"{path}: {imported} imported")
        return True, (f"Import finished: {imported} imported, {skipped} skipped "
                      f"(already exist), {len(errors)} failed.")


book_service = BookService()
