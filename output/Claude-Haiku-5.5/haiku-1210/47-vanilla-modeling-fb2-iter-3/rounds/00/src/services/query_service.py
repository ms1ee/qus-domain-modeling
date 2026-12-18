"""Read-only queries and statistics for books, users and circulation."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from models.loan import Loan
from utils.database import db_manager

LOAN_SELECT = ("SELECT ub.*, b.BookName AS BookName FROM user_book ub "
               "LEFT JOIN book b ON b.BookId = ub.BookId")


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


class QueryService:
    def search_books(self, title=None, author=None, category=None, book_id=None,
                     publisher=None) -> list[Book]:
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions: list[str] = []
        params: list = []
        if _clean(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{_clean(title)}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

    def get_book_status(self, book_id) -> dict | None:
        bid = _clean(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        book = Book.from_row(rows[0])
        records = [Loan.from_row(r) for r in db_manager.execute_query(
            LOAN_SELECT + " WHERE ub.BookId = ? ORDER BY ub.BorrowTime", (bid,))]
        borrowers = [loan for loan in records if loan.borrow_status == 1]
        queue = sorted((loan for loan in records if loan.booking_state > 0),
                       key=lambda loan: loan.booking_state)
        returned_count = len([loan for loan in records
                              if loan.borrow_status == 0 and loan.booking_state == 0 and loan.return_time])
        return {"book": book, "borrowers": borrowers, "queue": queue, "returned_count": returned_count}

    def get_user_history(self, student_id) -> dict:
        sid = _clean(student_id)
        records = [Loan.from_row(r) for r in db_manager.execute_query(
            LOAN_SELECT + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (sid,))]
        return {
            "borrowing": [loan for loan in records if loan.borrow_status == 1],
            "reserved": [loan for loan in records if loan.borrow_status == 0 and loan.booking_state > 0],
            "returned": [loan for loan in records if loan.borrow_status == 0 and loan.booking_state == 0],
        }

    def get_active_loans(self) -> list[Loan]:
        rows = db_manager.execute_query(
            LOAN_SELECT + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [Loan.from_row(r) for r in rows]

    def get_overdue_loans(self) -> list[Loan]:
        return [loan for loan in self.get_active_loans() if loan.is_overdue()]

    def _scalar(self, sql: str, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_statistics(self) -> dict:
        low_stock_rows = db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,))
        frequency_rows = db_manager.execute_query(
            "SELECT b.BookName AS title, b.BookId AS book_id, "
            "COUNT(CASE WHEN ub.BookingState = 0 THEN 1 END) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, title")
        category_rows = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS c FROM book "
            "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY c DESC")
        return {
            "total_titles": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT SUM(NumStorage) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "low_stock": [{"title": r["BookName"], "book_id": r["BookId"], "stock": int(r["NumStorage"] or 0)}
                          for r in low_stock_rows],
            "frequency": [{"title": r["title"], "book_id": r["book_id"], "count": int(r["times"] or 0)}
                          for r in frequency_rows],
            "category_distribution": {r["category"]: int(r["c"]) for r in category_rows},
        }


query_service = QueryService()
