"""Book catalogue management: CRUD, inventory fields and searches."""
import sqlite3

from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

UPDATE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
        return rows[0]["cnt"] if rows else 0

    @staticmethod
    def _check_common(book_name, auth, category, publisher, publish_time):
        checks = [validator.validate_book_title(book_name), validator.validate_author(auth)]
        if category:
            checks.append(validator.validate_category(category))
        if publisher:
            checks.append(validator.validate_publisher(publisher))
        if publish_time:
            checks.append(validator.validate_date(publish_time))
        for ok, msg in checks:
            if not ok:
                return False, msg
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        category = clean_text(category) or None
        publisher = clean_text(publisher) or None
        publish_time = clean_text(publish_time) or None
        if num_storage is None or clean_text(num_storage) == "":
            num_storage = 0
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        ok, msg = self._check_common(name, author, category, publisher, publish_time)
        if not ok:
            return False, msg
        ok, msg = validator.validate_quantity(num_storage)
        if not ok:
            return False, msg
        stock = int(clean_text(num_storage))
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use update to change its information."
        result = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, category, publisher, publish_time, stock, stock),
        )
        if result is None:
            return False, "Book could not be added due to a database error."
        log_operation("add_book", "system", f"book {bid} '{name}' added with stock {stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = clean_text(book_id)
        updates = {}
        if book_name is not None:
            name = clean_text(book_name)
            ok, msg = validator.validate_book_title(name)
            if not ok:
                return False, msg
            updates["book_name"] = name
        if auth is not None:
            author = clean_text(auth)
            ok, msg = validator.validate_author(author)
            if not ok:
                return False, msg
            updates["auth"] = author
        if category is not None:
            value = clean_text(category)
            if value:
                ok, msg = validator.validate_category(value)
                if not ok:
                    return False, msg
            updates["category"] = value or None
        if publisher is not None:
            value = clean_text(publisher)
            if value:
                ok, msg = validator.validate_publisher(value)
                if not ok:
                    return False, msg
            updates["publisher"] = value or None
        if publish_time is not None:
            value = clean_text(publish_time)
            if value:
                ok, msg = validator.validate_date(value)
                if not ok:
                    return False, msg
            updates["publish_time"] = value or None
        if num_storage is not None:
            ok, msg = validator.validate_quantity(num_storage)
            if not ok:
                return False, msg
            updates["num_storage"] = int(clean_text(num_storage))
        if not updates:
            return False, "No changes were provided."

        def _tx(cursor):
            cursor.execute("SELECT * FROM book WHERE BookId = ?", (bid,))
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Book not found.")
            current = dict(row)
            values = {UPDATE_COLUMNS[key]: value for key, value in updates.items() if key != "num_storage"}
            if "num_storage" in updates:
                # Stock is the total number of copies: copies on shelf + copies on loan.
                new_total = updates["num_storage"]
                cursor.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )
                on_loan = cursor.fetchone()["cnt"]
                delta = new_total - (int(current["NumStorage"]) + on_loan)
                new_storage = int(current["NumStorage"]) + delta
                new_can = int(current["NumCanBorrow"]) + delta
                if new_storage < 0 or new_can < 0:
                    raise ValueError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                if new_total < int(current["NumBookinged"] or 0):
                    raise ValueError(
                        f"Stock cannot be lower than the {current['NumBookinged']} pending reservations."
                    )
                values["NumStorage"] = new_storage
                values["NumCanBorrow"] = new_can
            columns = list(values.keys())
            sql = ("UPDATE book SET " + ", ".join(f"{col} = ?" for col in columns)
                   + ", UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?")
            cursor.execute(sql, tuple(values[col] for col in columns) + (bid,))
            return True

        try:
            db_manager.run_in_transaction(_tx)
        except (LookupError, ValueError) as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_book", "system", f"book {bid} updated: {', '.join(updates.keys())}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        bid = clean_text(book_id)

        def _tx(cursor):
            cursor.execute("SELECT * FROM book WHERE BookId = ?", (bid,))
            row = cursor.fetchone()
            if row is None:
                raise LookupError("Book not found.")
            book = dict(row)
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (bid,),
            )
            active = cursor.fetchone()["cnt"]
            if active > 0 or int(book["NumBookinged"] or 0) > 0:
                raise ValueError("This book cannot be deleted while copies are on loan or reservations exist.")
            cursor.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
            cursor.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            return book["BookName"]

        try:
            name = db_manager.run_in_transaction(_tx)
        except (LookupError, ValueError) as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", "system", f"book {bid} deleted")
        return True, f"Book '{name}' (ID: {bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Criteria are combined with AND; no criteria returns []."""
        clauses, params = [], []
        keyword = clean_text(title)
        if keyword:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(keyword)}%")
        value = clean_text(author)
        if value:
            clauses.append("Auth = ? COLLATE NOCASE")
            params.append(value)
        value = clean_text(category)
        if value:
            clauses.append("Category = ? COLLATE NOCASE")
            params.append(value)
        value = clean_text(publisher)
        if value:
            clauses.append("Publisher = ? COLLATE NOCASE")
            params.append(value)
        value = clean_text(book_id)
        if value:
            clauses.append("BookId = ?")
            params.append(value)
        if not clauses:
            return []
        sql = "SELECT * FROM book WHERE " + " AND ".join(clauses) + " ORDER BY BookName"
        return db_manager.execute_query(sql, tuple(params))

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_id(self, book_id):
        return self.search_books(book_id=book_id)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)


book_service = BookService()
