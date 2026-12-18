"""Read-only queries: book status and personal circulation history."""
from services.book_service import book_service
from services.borrow_service import fetch_circulations
from utils.database import db_manager
from utils.validators import validator


class QueryService:
    def get_book_status(self, book_id):
        """Return book details with active loans, queue and history count; None if not found."""
        ok, _ = validator.validate_book_id(book_id)
        if not ok:
            return None
        bid = str(book_id).strip()
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        loans = fetch_circulations(
            "ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId", (bid,))
        reservations = fetch_circulations(
            "ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookingState",
            (bid,))
        returned = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND ReturnTime IS NOT NULL", (bid,))[0]["cnt"]
        return {"book": book, "loans": loans, "reservations": reservations, "returned_count": returned}

    def get_user_history(self, student_id):
        """Return the user's borrowed items, queued reservations and returned records."""
        sid = str(student_id or "").strip()
        return {
            "borrowed": fetch_circulations(
                "ur.StudentId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId", (sid,)),
            "reserved": fetch_circulations(
                "ur.StudentId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 "
                "ORDER BY ur.BookingState", (sid,)),
            "returned": fetch_circulations(
                "ur.StudentId = ? AND ur.BorrowState = 0 AND ur.ReturnTime IS NOT NULL "
                "ORDER BY ur.ReturnTime DESC, ur.RecordId DESC", (sid,)),
        }


query_service = QueryService()
