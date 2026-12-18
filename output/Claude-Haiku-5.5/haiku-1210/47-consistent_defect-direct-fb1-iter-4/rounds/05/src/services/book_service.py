"""Book catalogue management and inventory maintenance."""
from config.settings import LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_operation
from utils.validators import clean_text, validator

BOOK_FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


class BookService:
    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy (partial) match; other fields are exact matches."""
        conditions = []
        params = []
        keyword = clean_text(title)
        if keyword:
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        exact_fields = (("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher))
        for column, value in exact_fields:
            text = clean_text(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, tuple(params))

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        pub_time = clean_text(publish_time)
        stock_raw = 0 if num_storage in (None, "") else num_storage
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_time),
            validator.validate_non_negative_int(stock_raw),
        ]
        for ok, err in checks:
            if not ok:
                return False, err
        stock = validator.to_int(stock_raw)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pub_time or None, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", auth_service.current_actor(), f"added book {bid}: {name}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def update_book(self, book_id, **changes):
        """Update book fields. Blank values keep the current value.
        Keyword arguments: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = clean_text(book_id)
        updates = {}
        for key, raw in changes.items():
            if key not in BOOK_FIELD_COLUMNS:
                return False, f"Unknown field: {key}"
            value = clean_text(raw)
            if value == "":
                continue
            if key == "book_name":
                ok, err = validator.validate_book_name(value)
            elif key == "auth":
                ok, err = validator.validate_author(value)
            elif key == "category":
                ok, err = validator.validate_category(value)
            elif key == "publisher":
                ok, err = validator.validate_publisher(value)
            elif key == "publish_time":
                ok, err = validator.validate_date(value)
            else:
                ok, err = validator.validate_non_negative_int(value)
            if not ok:
                return False, err
            updates[key] = validator.to_int(value) if key == "num_storage" else value
        if not updates:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                book = rows[0]
                assignments = {BOOK_FIELD_COLUMNS[key]: value for key, value in updates.items()}
                if "num_storage" in updates:
                    new_total = updates["num_storage"]
                    on_loan = book["NumStorage"] - book["NumCanBorrow"]
                    if new_total < on_loan:
                        raise BusinessError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if new_total < book["NumBookinged"]:
                        raise BusinessError(f"Stock cannot be lower than the {book['NumBookinged']} pending reservations.")
                    assignments["NumCanBorrow"] = new_total - on_loan
                set_clause = ", ".join(f"{column} = ?" for column in assignments)
                tx.update(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(assignments.values()) + (bid,),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", auth_service.current_actor(),
                      f"updated book {bid}: fields={', '.join(sorted(updates))}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books without any circulation records can be deleted."""
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessError("Book not found.")
                records = tx.query("SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (bid,))[0]["n"]
                if records:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", auth_service.current_actor(), f"deleted book {bid}")
        return True, f"Book {bid} has been deleted."

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None if not found."""
        bid = clean_text(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, "
            f"date(ub.BorrowTime, '+{LOAN_PERIOD_DAYS} days') AS DueDate "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
