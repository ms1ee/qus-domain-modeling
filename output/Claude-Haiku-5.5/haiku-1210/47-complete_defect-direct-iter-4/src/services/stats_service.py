"""Statistics and status queries for administrators and users."""
from config import settings
from services.book_service import book_service
from services.borrow_service import calculate_due_date, is_overdue
from utils.database import db_manager, DatabaseError
from utils.validators import validator
from datetime import date


class StatsService:

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return None

    def get_overview(self):
        """Return a dict of system totals, or None on database error."""
        rows = self._query(
            "SELECT "
            "(SELECT COUNT(*) FROM book) AS total_titles, "
            "(SELECT COALESCE(SUM(NumStorage), 0) FROM book) AS total_copies, "
            "(SELECT COUNT(*) FROM user) AS total_users, "
            "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 1) AS active_loans, "
            "(SELECT COUNT(*) FROM user_book WHERE BookingState > 0) AS reservations")
        if rows is None or not rows:
            return None
        return dict(rows[0])

    def get_low_stock_books(self):
        """Books whose stock quantity is below the low-stock threshold."""
        rows = self._query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (settings.LOW_STOCK_THRESHOLD,))
        return rows or []

    def get_circulation_frequency(self):
        """All books sorted by how many times they have been borrowed (descending)."""
        rows = self._query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(u.RecordId) AS Times "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")
        return rows or []

    def get_active_loans(self):
        rows = self._query(
            "SELECT u.StudentId AS StudentId, u.BookId AS BookId, b.BookName AS BookName, "
            "u.BorrowTime AS BorrowTime FROM user_book u "
            "LEFT JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId")
        rows = rows or []
        today = date.today()
        for row in rows:
            row["DueDate"] = calculate_due_date(row["BorrowTime"]) or "-"
            row["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"], today) else "On time"
        return rows

    def get_reservation_queue(self):
        rows = self._query(
            "SELECT u.BookId AS BookId, b.BookName AS BookName, u.BookingState AS QueuePosition, "
            "u.StudentId AS StudentId FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BookingState > 0 ORDER BY u.BookId, u.BookingState")
        return rows or []

    def get_book_status(self, book_id):
        """Detailed book information with its circulation status, or None."""
        bid = "" if book_id is None else str(book_id).strip()
        ok, _ = validator.validate_book_id(bid)
        if not ok:
            return None
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        loans = self._query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime, RecordId", (bid,)) or []
        queue = self._query(
            "SELECT BookingState AS QueuePosition, StudentId FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState", (bid,)) or []
        times = self._query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))
        today = date.today()
        for row in loans:
            row["DueDate"] = calculate_due_date(row["BorrowTime"]) or "-"
            row["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"], today) else "On time"
        return {
            "book": book,
            "active_loans": loans,
            "reservation_queue": queue,
            "times_borrowed": times[0]["c"] if times else 0,
        }


stats_service = StatsService()
