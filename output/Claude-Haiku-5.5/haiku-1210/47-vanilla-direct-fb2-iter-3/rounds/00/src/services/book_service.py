"""Book management: CRUD, inventory maintenance, search and status queries."""

import sqlite3

from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")

SEARCHABLE_COLUMNS = {"Auth": "author", "Category": "category",
                      "BookId": "book ID", "Publisher": "publisher"}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name) or ""
        bid = _clean(book_id) or ""
        author = _clean(auth) or ""
        cat = _clean(category)
        pub = _clean(publisher)
        pub_time = _clean(publish_time)

        ok, message = validator.validate_book_name(name)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        ok, message = validator.validate_author(author)
        if not ok:
            return False, message
        ok, message = validator.validate_category(cat)
        if not ok:
            return False, message
        ok, message = validator.validate_publisher(pub)
        if not ok:
            return False, message
        ok, message = validator.validate_optional_date(pub_time)
        if not ok:
            return False, message
        ok, message = validator.validate_non_negative_int(num_storage)
        if not ok:
            return False, message
        stock = int(str(num_storage).strip())

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."

        saved = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat, pub, pub_time, stock, stock),
        )
        if not saved:
            return False, "Adding the book failed due to a database error."
        log_operation("book_add", "system", f"book {bid} added with stock {stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with stock {stock}."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if bid is None:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId")

    def update_book(self, book_id, fields):
        """fields: dict of column -> new value. Allowed: BookName, Auth, Category, Publisher,
        PublishTime, NumStorage. None (or empty) clears optional columns."""
        bid = _clean(book_id) or ""
        if not isinstance(fields, dict) or not fields:
            return False, "No changes were supplied."
        validators = {
            "BookName": validator.validate_book_name,
            "Auth": validator.validate_author,
            "Category": validator.validate_category,
            "Publisher": validator.validate_publisher,
            "PublishTime": validator.validate_optional_date,
            "NumStorage": validator.validate_non_negative_int,
        }
        updates = {}
        for column, value in fields.items():
            if column not in validators:
                return False, f"Field '{column}' cannot be updated."
            text = "" if value is None else str(value).strip()
            ok, message = validators[column](text)
            if not ok:
                return False, message
            if column == "NumStorage":
                updates[column] = int(text)
            else:
                updates[column] = text if text else None

        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if row is None:
                    return False, "Book not found."
                if "NumStorage" in updates:
                    new_storage = updates["NumStorage"]
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_storage < on_loan:
                        return False, (f"Stock cannot be lower than the {on_loan} copy(ies) "
                                       "currently on loan.")
                    if new_storage < row["NumBookinged"]:
                        return False, (f"Stock cannot be lower than the {row['NumBookinged']} "
                                       "active reservation(s).")
                    updates["NumCanBorrow"] = new_storage - on_loan
                assignments = [f"{column} = ?" for column in updates]
                params = list(updates.values())
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params)
                )
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("book_update", "system", f"book {bid} modified: {sorted(fields.keys())}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        bid = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookId FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                records = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["cnt"]
                if records:
                    return False, ("Cannot delete: this book has circulation records "
                                   f"({records}). Only books without records can be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("book_delete", "system", f"book {bid} deleted")
        return True, f"Book {bid} has been deleted."

    # ----- search ----------------------------------------------------------------
    def search_by_title(self, keyword):
        """Fuzzy (partial, case-insensitive for ASCII) match on the title."""
        text = _clean(keyword)
        if text is None:
            return []
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{escaped}%",),
        )

    def _search_exact(self, column, value):
        text = _clean(value)
        if text is None:
            return []
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE {column} = ? ORDER BY BookId", (text,)
        )

    def search_by_author(self, author):
        return self._search_exact("Auth", author)

    def search_by_category(self, category):
        return self._search_exact("Category", category)

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        return self._search_exact("Publisher", publisher)

    # ----- status ----------------------------------------------------------------
    def get_book_status(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        borrowers = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime",
            (bid,),
        )
        queue = db_manager.execute_query(
            "SELECT BookingState AS QueuePosition, StudentId FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        return {"book": book, "borrowers": borrowers, "queue": queue}


book_service = BookService()
