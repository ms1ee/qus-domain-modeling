"""Book management: CRUD, multi-condition search and inventory consistency."""
from __future__ import annotations

from models.book import Book
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _clean(value: str | None) -> str | None:
    text = "" if value is None else str(value).strip()
    return text or None


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Operations on the book table. Permission checks happen in the menus."""

    def get_book_by_id(self, book_id: str) -> Book | None:
        if not book_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id.strip(),))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list[Book]:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name: str, book_id: str, auth: str, category: str | None = None,
                 publisher: str | None = None, publish_time: str | None = None,
                 num_storage: int | str | None = 0) -> tuple[bool, str]:
        book_name = (book_name or "").strip()
        book_id = (book_id or "").strip()
        auth = (auth or "").strip()
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        if num_storage is None or str(num_storage).strip() == "":
            num_storage = 0
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(str(num_storage).strip())
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID {book_id} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", auth_service.operator_id(), f"added book {book_id} '{book_name}' x{stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def search_books(self, title: str | None = None, author: str | None = None,
                     category: str | None = None, book_id: str | None = None,
                     publisher: str | None = None) -> list[Book]:
        clauses: list[str] = []
        params: list = []
        if _clean(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title.strip())}%")
        if _clean(author):
            clauses.append("Auth = ?")
            params.append(author.strip())
        if _clean(category):
            clauses.append("Category = ?")
            params.append(category.strip())
        if _clean(book_id):
            clauses.append("BookId = ?")
            params.append(book_id.strip())
        if _clean(publisher):
            clauses.append("Publisher = ?")
            params.append(publisher.strip())
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        try:
            rows = db_manager.execute_query(f"SELECT * FROM book{where} ORDER BY BookName, BookId", tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id: str, book_name: str | None = None, auth: str | None = None,
                    category: str | None = None, publisher: str | None = None,
                    publish_time: str | None = None, num_storage: int | str | None = None) -> tuple[bool, str]:
        updates: dict[str, object] = {}
        if _clean(book_name) is not None:
            ok, msg = validator.validate_book_name(book_name)
            if not ok:
                return False, msg
            updates["BookName"] = book_name.strip()
        if _clean(auth) is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            updates["Auth"] = auth.strip()
        if _clean(category) is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            updates["Category"] = category.strip()
        if _clean(publisher) is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            updates["Publisher"] = publisher.strip()
        if _clean(publish_time) is not None:
            ok, msg = validator.validate_date(publish_time)
            if not ok:
                return False, msg
            updates["PublishTime"] = publish_time.strip()
        new_stock: int | None = None
        if num_storage is not None and str(num_storage).strip() != "":
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                return False, msg
            new_stock = int(str(num_storage).strip())
        if not updates and new_stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as tx:
                row = tx.one("SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,))
                if row is None:
                    raise BusinessRuleError("Book not found.")
                if new_stock is not None:
                    loaned = row["NumStorage"] - row["NumCanBorrow"]
                    if new_stock < loaned:
                        raise BusinessRuleError(f"Stock cannot be lower than the {loaned} copies currently on loan.")
                    if new_stock < row["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {row['NumBookinged']} pending reservations.")
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_stock - loaned
                assignments = ", ".join(f"{column} = ?" for column in updates)
                tx.update(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(updates.values()) + (book_id,),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", auth_service.operator_id(), f"updated book {book_id}: {', '.join(updates)}")
        return True, f"Book {book_id} updated successfully."

    def delete_book(self, book_id: str) -> tuple[bool, str]:
        try:
            with db_manager.transaction() as tx:
                if tx.one("SELECT BookId FROM book WHERE BookId = ?", (book_id,)) is None:
                    raise BusinessRuleError("Book not found.")
                records = tx.one("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_id,))
                if records and records["c"] > 0:
                    raise BusinessRuleError("This book has circulation records and cannot be deleted.")
                tx.update("DELETE FROM book WHERE BookId = ?", (book_id,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", auth_service.operator_id(), f"deleted book {book_id}")
        return True, f"Book {book_id} deleted."


book_service = BookService()
