"""Query and statistics service for circulation data."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.dates import due_date_str, is_overdue
from utils.database import DatabaseError, db_manager


def _annotate(rows):
    """Add DueDate and Overdue fields to loan rows."""
    for row in rows:
        row["DueDate"] = due_date_str(row.get("BorrowTime"))
        row["Overdue"] = "YES" if is_overdue(row.get("BorrowTime")) else "no"
    return rows


LOAN_SQL = (
    "SELECT ub.StudentId AS StudentId, u.Name AS Name, ub.BookId AS BookId, "
    "b.BookName AS BookName, ub.BorrowTime AS BorrowTime "
    "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
    "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1"
)

RESERVATION_SQL = (
    "SELECT ub.BookId AS BookId, b.BookName AS BookName, ub.StudentId AS StudentId, "
    "u.Name AS Name, ub.BookingState AS BookingState "
    "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
    "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0"
)


class CirculationService:
    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_user_records(self, student_id):
        """Return borrowed, reserved and history records of a user, or None on failure."""
        sid = "" if student_id is None else str(student_id).strip()
        try:
            borrowed = db_manager.execute_query(
                "SELECT ub.BookId AS BookId, b.BookName AS BookName, ub.BorrowTime AS BorrowTime "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (sid,))
            reserved = db_manager.execute_query(
                "SELECT ub.BookId AS BookId, b.BookName AS BookName, ub.BookingState AS BookingState "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (sid,))
            history = db_manager.execute_query(
                "SELECT h.BookId AS BookId, b.BookName AS BookName, h.BorrowTime AS BorrowTime, "
                "h.ReturnTime AS ReturnTime FROM borrow_history h JOIN book b ON b.BookId = h.BookId "
                "WHERE h.StudentId = ? ORDER BY h.HistoryId DESC", (sid,))
        except DatabaseError:
            return None
        return {"borrowed": _annotate(borrowed), "reserved": reserved, "history": history}

    def get_active_loans(self):
        return _annotate(self._query(LOAN_SQL + " ORDER BY ub.BorrowTime, ub.StudentId"))

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Overdue"] == "YES"]

    def get_reservations(self):
        return self._query(RESERVATION_SQL + " ORDER BY ub.BookId, ub.BookingState")

    def get_circulation_frequency(self):
        """All books sorted by how many times they have been borrowed (descending)."""
        return self._query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(h.HistoryId) AS Times "
            "FROM book b LEFT JOIN borrow_history h ON h.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName")

    def get_book_status(self, book_id):
        """Detailed book information with its circulation status, or None if not found."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = _annotate(self._query(LOAN_SQL + " AND ub.BookId = ? ORDER BY ub.BorrowTime", (bid,)))
        reservations = self._query(RESERVATION_SQL + " AND ub.BookId = ? ORDER BY ub.BookingState", (bid,))
        total_rows = self._query("SELECT COUNT(*) AS c FROM borrow_history WHERE BookId = ?", (bid,))
        total = total_rows[0]["c"] if total_rows else 0
        return {"book": book, "loans": loans, "reservations": reservations, "total_borrows": total}

    def get_statistics(self):
        """System-wide statistics, or None on database failure."""
        try:
            total_books = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]
            total_users = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
            active_loans = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
            active_reservations = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"]
            low_stock = db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (LOW_STOCK_THRESHOLD,))
        except DatabaseError:
            return None
        return {
            "total_books": total_books,
            "total_users": total_users,
            "active_loans": active_loans,
            "active_reservations": active_reservations,
            "low_stock": low_stock,
            "frequency": self.get_circulation_frequency(),
        }


circulation_service = CirculationService()
