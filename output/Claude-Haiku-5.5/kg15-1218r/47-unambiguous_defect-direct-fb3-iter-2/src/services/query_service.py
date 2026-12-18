"""Read-only queries for circulation records and book status."""
from datetime import date, timedelta

from config import settings
from utils.database import db_manager, DatabaseError


def due_date_for(borrow_day):
    """Return the due date (ISO string) for a loan starting on borrow_day."""
    return (date.fromisoformat(str(borrow_day)) + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()


class QueryService:
    """Provides personal circulation history, active loans and book status."""

    def get_user_circulation(self, student_id):
        sid = "" if student_id is None else str(student_id).strip()
        empty = {"borrowed": [], "reserved": [], "history": []}
        if not sid:
            return empty
        today = date.today().isoformat()
        try:
            borrowed = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime",
                (sid,))
            reserved = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BookingState, b.NumCanBorrow FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? AND u.BookingState > 0 AND u.BorrowState = 0 ORDER BY u.BookId",
                (sid,))
            history = db_manager.execute_query(
                "SELECT h.BookId, COALESCE(b.BookName, '(deleted book)') AS BookName, "
                "h.BorrowTime, h.ReturnTime FROM circulation_history h "
                "LEFT JOIN book b ON b.BookId = h.BookId "
                "WHERE h.StudentId = ? ORDER BY h.HistoryId DESC",
                (sid,))
        except DatabaseError:
            return empty

        for item in borrowed:
            due = due_date_for(item["BorrowTime"])
            item["DueDate"] = due
            item["Status"] = "OVERDUE" if today > due else "ON LOAN"
        for item in reserved:
            item["Queue"] = item.pop("BookingState")
            ready = item["Queue"] == 1 and (item.get("NumCanBorrow") or 0) > 0
            item["Status"] = "READY TO BORROW" if ready else "WAITING"
        return {"borrowed": borrowed, "reserved": reserved, "history": history}

    def get_book_status(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not rows:
                return None
            book = rows[0]
            book["Borrowers"] = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime", (bid,))
            book["Queue"] = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState", (bid,))
            count_rows = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM circulation_history WHERE BookId = ?", (bid,))
            book["TotalBorrowCount"] = count_rows[0]["cnt"] if count_rows else 0
        except DatabaseError:
            return None
        return book

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, s.Name, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "JOIN user s ON s.StudentId = u.StudentId "
                "JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime")
        except DatabaseError:
            return []
        today = date.today().isoformat()
        for row in rows:
            due = due_date_for(row["BorrowTime"])
            row["DueDate"] = due
            row["Status"] = "OVERDUE" if today > due else "ON LOAN"
        return rows


query_service = QueryService()
