"""Read-only queries: personal records, book status, statistics."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from models.book import Book
from utils.database import db_manager

LOAN_SQL = (
    "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName "
    "FROM user_book ub JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1"
)
RESERVATION_SQL = (
    "SELECT ub.StudentId, ub.BookId, ub.BookingState AS QueueNumber, b.BookName "
    "FROM user_book ub JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0"
)


def _parse_date(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _decorate_loan(row):
    borrow = _parse_date(row.get("BorrowTime"))
    due = borrow + timedelta(days=LOAN_PERIOD_DAYS) if borrow else None
    overdue = due is not None and date.today() > due
    return {
        "StudentId": row.get("StudentId"),
        "BookId": row.get("BookId"),
        "BookName": row.get("BookName"),
        "BorrowTime": row.get("BorrowTime"),
        "DueDate": due.isoformat() if due else "-",
        "Status": "Overdue" if overdue else "On time",
    }


class QueryService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_user_records(self, student_id):
        """Return current loans, reservations and past returns for one user."""
        current = [_decorate_loan(r) for r in db_manager.execute_query(
            LOAN_SQL + " AND ub.StudentId = ? ORDER BY ub.BorrowTime", (student_id,))]
        reservations = db_manager.execute_query(
            RESERVATION_SQL + " AND ub.StudentId = ? ORDER BY ub.BookingState", (student_id,))
        history = db_manager.execute_query(
            "SELECT ub.BookId, ub.BorrowTime, ub.ReturnTime, b.BookName "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.ReturnTime IS NOT NULL "
            "ORDER BY ub.ReturnTime DESC", (student_id,))
        return {"current": current, "reservations": reservations, "history": history}

    def get_active_loans(self):
        return [_decorate_loan(r) for r in db_manager.execute_query(
            LOAN_SQL + " ORDER BY ub.BorrowTime")]

    def get_reservations(self):
        return db_manager.execute_query(RESERVATION_SQL + " ORDER BY ub.BookId, ub.BookingState")

    def get_book_status(self, book_id):
        """Detailed book information with its circulation status, or None if not found."""
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        if not rows:
            return None
        book = Book.from_row(rows[0])
        loans = [_decorate_loan(r) for r in db_manager.execute_query(
            LOAN_SQL + " AND ub.BookId = ? ORDER BY ub.BorrowTime", (book_id,))]
        reservations = db_manager.execute_query(
            RESERVATION_SQL + " AND ub.BookId = ? ORDER BY ub.BookingState", (book_id,))
        history_count = self._scalar(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND ReturnTime IS NOT NULL",
            (book_id,))
        return {"book": book, "active_loans": loans, "reservations": reservations,
                "history_count": history_count}

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self, limit=None):
        sql = ("SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.BookId) AS Frequency "
               "FROM book b LEFT JOIN user_book ub ON b.BookId = ub.BookId "
               "AND (ub.ReturnTime IS NOT NULL OR ub.BorrowState = 1) "
               "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName")
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (int(limit),)
        return db_manager.execute_query(sql, params)

    def get_system_statistics(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "low_stock_books": self.get_low_stock_books(),
            "circulation_frequency": self.get_circulation_frequency(),
        }


query_service = QueryService()
