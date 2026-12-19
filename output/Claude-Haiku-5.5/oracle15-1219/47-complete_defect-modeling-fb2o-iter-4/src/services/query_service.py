"""Query and statistics service: circulation records, book status and system statistics."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.database import db_manager
from utils.errors import DatabaseError
from utils.logger import log_error


def _due_date(borrow_time):
    try:
        return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
    except ValueError:
        return None


def _loan_row(row):
    due = _due_date(row.get("BorrowTime"))
    overdue = bool(due and date.today() > due)
    row["DueDate"] = due.isoformat() if due else "-"
    row["Status"] = "Overdue" if overdue else "On loan"
    return row


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    value = list(rows[0].values())[0]
    return int(value or 0)


class QueryService:
    """Read-only queries and statistics."""

    def get_user_circulation(self, student_id):
        """Return dict with 'borrowed', 'reservations' and 'history' lists for a user."""
        sid = str(student_id).strip()
        try:
            borrowed = db_manager.execute_query(
                """SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime
                   FROM user_book ub JOIN book b ON b.BookId = ub.BookId
                   WHERE ub.StudentId = ? AND ub.BorrowState = 1
                   ORDER BY ub.BorrowTime, ub.RecordId""",
                (sid,),
            )
            reservations = db_manager.execute_query(
                """SELECT ub.BookingState, ub.BookId, b.BookName, ub.BorrowTime
                   FROM user_book ub JOIN book b ON b.BookId = ub.BookId
                   WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0
                   ORDER BY ub.BookingState""",
                (sid,),
            )
            history = db_manager.execute_query(
                """SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime
                   FROM user_book ub JOIN book b ON b.BookId = ub.BookId
                   WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0
                   AND ub.ReturnTime IS NOT NULL
                   ORDER BY ub.ReturnTime DESC, ub.RecordId DESC""",
                (sid,),
            )
        except DatabaseError:
            return {"borrowed": [], "reservations": [], "history": []}
        return {
            "borrowed": [_loan_row(row) for row in borrowed],
            "reservations": reservations,
            "history": history,
        }

    def get_active_loans(self):
        """All currently borrowed items with due dates and overdue status."""
        try:
            rows = db_manager.execute_query(
                """SELECT ub.RecordId, ub.StudentId, u.Name AS UserName, ub.BookId,
                          b.BookName, ub.BorrowTime
                   FROM user_book ub
                   LEFT JOIN user u ON u.StudentId = ub.StudentId
                   LEFT JOIN book b ON b.BookId = ub.BookId
                   WHERE ub.BorrowState = 1
                   ORDER BY ub.BorrowTime, ub.RecordId"""
            )
        except DatabaseError:
            return []
        return [_loan_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Detailed book information and circulation status, or None if the book does not exist."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book.bookId
        try:
            loans = db_manager.execute_query(
                """SELECT ub.StudentId, u.Name AS UserName, ub.BorrowTime
                   FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId
                   WHERE ub.BookId = ? AND ub.BorrowState = 1
                   ORDER BY ub.BorrowTime, ub.RecordId""",
                (bid,),
            )
            reservations = db_manager.execute_query(
                """SELECT ub.BookingState, ub.StudentId, u.Name AS UserName
                   FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId
                   WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0
                   ORDER BY ub.BookingState""",
                (bid,),
            )
            total = _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))
        except DatabaseError:
            loans, reservations, total = [], [], 0
        return {
            "book": book,
            "active_loans": [_loan_row(row) for row in loans],
            "reservations": reservations,
            "total_circulations": total,
        }

    def get_statistics(self):
        """System-wide statistics for administrators."""
        try:
            total_books = _scalar("SELECT COUNT(*) AS cnt FROM book")
            total_users = _scalar("SELECT COUNT(*) AS cnt FROM user")
            active_loans = _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")
            reservations = _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")
            loans = self.get_active_loans()
            overdue = sum(1 for item in loans if item["Status"] == "Overdue")
            low_stock = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
            frequency = db_manager.execute_query(
                """SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS times
                   FROM book b
                   LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0
                   GROUP BY b.BookId, b.BookName
                   ORDER BY times DESC, b.BookName""",
            )
        except DatabaseError as exc:
            log_error("statistics", str(exc))
            return None
        return {
            "total_books": total_books,
            "total_users": total_users,
            "active_loans": active_loans,
            "reservations": reservations,
            "overdue_loans": overdue,
            "low_stock": low_stock,
            "circulation_frequency": frequency,
        }


query_service = QueryService()
