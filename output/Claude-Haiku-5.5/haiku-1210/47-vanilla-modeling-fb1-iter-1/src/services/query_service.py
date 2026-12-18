"""Circulation queries: personal history, book status, loans."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS
from models.entities import Book
from services.book_service import BOOK_SELECT
from utils.database import DatabaseError, db_manager
from utils.validators import clean

HISTORY_SELECT = (
    "SELECT ub.StudentId AS studentId, ub.BookId AS bookId, b.BookName AS bookName, "
    "ub.BorrowTime AS borrowTime, ub.ReturnTime AS returnTime, ub.BorrowState AS borrowState, "
    "ub.BookingState AS bookingState FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId"
)


class QueryService:
    def _with_due(self, rows):
        today = date.today()
        for row in rows:
            row["dueDate"] = None
            row["overdue"] = False
            if row.get("borrowState") == 1 and row.get("borrowTime"):
                try:
                    due = date.fromisoformat(str(row["borrowTime"])[:10]) + timedelta(days=LOAN_PERIOD_DAYS)
                    row["dueDate"] = due.isoformat()
                    row["overdue"] = today > due
                except ValueError:
                    pass
        return rows

    def get_user_history(self, student_id):
        """Return {'current', 'reservations', 'past'} lists, or None on database errors."""
        sid = clean(student_id)
        try:
            rows = self._with_due(db_manager.execute_query(
                HISTORY_SELECT + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (sid,)))
        except DatabaseError:
            return None
        current = [r for r in rows if r["borrowState"] == 1]
        reservations = [r for r in rows if r["borrowState"] != 1 and (r["bookingState"] or 0) > 0]
        past = [r for r in rows if r["borrowState"] != 1 and not r["bookingState"]
                and r["returnTime"] is not None]
        return {"current": current, "reservations": reservations, "past": past}

    def get_book_status(self, book_id):
        bid = clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(BOOK_SELECT + " WHERE BookId = ?", (bid,))
            if not rows:
                return None
            book = Book.from_row(rows[0])
            loans = self._with_due(db_manager.execute_query(
                HISTORY_SELECT + " WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,)))
            queue = db_manager.execute_query(
                HISTORY_SELECT + " WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (bid,))
            returned = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND ReturnTime IS NOT NULL", (bid,)
            )[0]["c"]
        except DatabaseError:
            return None
        return {"book": book, "active_loans": loans, "reservations": queue, "returned_count": returned}

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(HISTORY_SELECT + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        except DatabaseError:
            return []
        return self._with_due(rows)

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["overdue"]]

    def get_reservation_queue(self, book_id):
        bid = clean(book_id)
        try:
            return db_manager.execute_query(
                HISTORY_SELECT + " WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (bid,))
        except DatabaseError:
            return []


query_service = QueryService()
