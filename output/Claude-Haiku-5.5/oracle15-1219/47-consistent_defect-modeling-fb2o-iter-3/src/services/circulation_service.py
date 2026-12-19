"""Circulation queries and system statistics."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.database import db_manager, DatabaseError
from utils.validators import validator

_VIEW_QUERY = (
    "SELECT l.LoanId, l.StudentId, l.BookId, l.BorrowTime, l.ReturnTime, "
    "l.BorrowState, l.BookingState, b.BookName AS BookName, u.Name AS UserName "
    "FROM user_book l "
    "LEFT JOIN book b ON b.BookId = l.BookId "
    "LEFT JOIN user u ON u.StudentId = l.StudentId"
)


def _parse_date(text):
    if not text:
        return None
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _to_view(row: dict) -> dict:
    borrowed = int(row.get("BorrowState") or 0) == 1
    start = _parse_date(row.get("BorrowTime"))
    due = start + timedelta(days=LOAN_PERIOD_DAYS) if (borrowed and start) else None
    return {
        "loan_id": row.get("LoanId"),
        "student_id": row.get("StudentId"),
        "user_name": row.get("UserName"),
        "book_id": row.get("BookId"),
        "book_name": row.get("BookName") or "(unknown)",
        "borrow_time": row.get("BorrowTime"),
        "return_time": row.get("ReturnTime"),
        "borrow_state": borrowed,
        "booking_state": int(row.get("BookingState") or 0),
        "due_date": due.isoformat() if due else None,
        "overdue": bool(due and date.today() > due),
    }


class CirculationService:
    """Read-only circulation views and statistics."""

    def _query_views(self, where: str = "", params=(), order: str = "") -> list:
        sql = _VIEW_QUERY + (f" WHERE {where}" if where else "") + (f" ORDER BY {order}" if order else "")
        return [_to_view(r) for r in db_manager.execute_query(sql, params)]

    def get_user_circulation(self, student_id) -> dict:
        """Current loans, reservations and past records for one user."""
        sid = "" if student_id is None else str(student_id).strip()
        if not validator.validate_student_id(sid)[0]:
            return {"current": [], "reservations": [], "history": []}
        try:
            views = self._query_views("l.StudentId = ?", (sid,), "l.LoanId DESC")
        except DatabaseError:
            return {"current": [], "reservations": [], "history": []}
        current = [v for v in views if v["borrow_state"]]
        reservations = [v for v in views if not v["borrow_state"] and v["booking_state"] > 0]
        history = [v for v in views if not v["borrow_state"] and v["booking_state"] == 0]
        return {"current": current, "reservations": reservations, "history": history}

    def get_active_loans(self) -> list:
        """All books currently on loan, ordered by borrow date."""
        return self._query_views("l.BorrowState = 1", (), "l.BorrowTime, l.LoanId")

    def get_all_reservations(self) -> list:
        """All reservation queue entries, grouped by book and ordered by queue number."""
        return self._query_views("l.BorrowState = 0 AND l.BookingState > 0", (),
                                 "l.BookId, l.BookingState")

    def get_book_status(self, book_id):
        """Book details plus its circulation status. Returns dict or None if not found."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        views = self._query_views("l.BookId = ?", (book.book_id,), "l.LoanId")
        active = [v for v in views if v["borrow_state"]]
        reservations = [v for v in views if not v["borrow_state"] and v["booking_state"] > 0]
        history_count = len([v for v in views if not v["borrow_state"] and v["booking_state"] == 0])
        return {
            "book": book,
            "active_loans": active,
            "reservations": reservations,
            "history_count": history_count,
        }

    def get_circulation_frequency(self) -> list:
        """Books sorted by how many times they have been borrowed (highest first)."""
        rows = db_manager.execute_query(
            """SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(l.LoanId) AS Frequency
               FROM book b
               LEFT JOIN user_book l ON l.BookId = b.BookId AND l.BookingState = 0
               GROUP BY b.BookId, b.BookName
               ORDER BY Frequency DESC, b.BookName ASC"""
        )
        return [{"book_id": r["BookId"], "book_name": r["BookName"],
                 "frequency": int(r["Frequency"])} for r in rows]

    def get_low_stock_books(self, threshold: int = LOW_STOCK_THRESHOLD) -> list:
        """Books whose stock quantity is below the threshold."""
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (int(threshold),),
        )
        return [{"title": r["BookName"], "book_id": r["BookId"],
                 "stock": int(r["NumStorage"] or 0)} for r in rows]

    def get_category_distribution(self) -> list:
        """Number of book titles per category."""
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, "
            "COUNT(*) AS count FROM book GROUP BY category ORDER BY count DESC"
        )
        return [{"category": r["category"], "count": int(r["count"])} for r in rows]

    def get_system_overview(self) -> dict:
        """Totals used by the system statistics screen."""
        def scalar(sql, params=()):
            rows = db_manager.execute_query(sql, params)
            return int(list(rows[0].values())[0] or 0) if rows else 0

        active = self.get_active_loans()
        return {
            "total_books": scalar("SELECT COUNT(*) FROM book"),
            "total_copies": scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "total_users": scalar("SELECT COUNT(*) FROM user"),
            "active_loans": len(active),
            "overdue_loans": len([v for v in active if v["overdue"]]),
            "reservations": scalar(
                "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "low_stock_titles": len(self.get_low_stock_books()),
        }


circulation_service = CirculationService()
