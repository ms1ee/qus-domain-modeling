"""Read-only queries: statistics, book status, circulation lists."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import compute_due
from utils.database import db_manager
from utils.validators import clean_text


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    return rows[0]["c"] if rows else 0


class QueryService:
    def get_circulation_frequency(self):
        """Books sorted by number of loans (descending)."""
        return db_manager.execute_query(
            """SELECT b.BookId AS book_id, b.BookName AS title, COUNT(ub.StudentId) AS times
               FROM book b LEFT JOIN user_book ub
                    ON ub.BookId = b.BookId AND ub.BookingState = 0
               GROUP BY b.BookId, b.BookName
               ORDER BY times DESC, b.BookName""")

    def get_low_stock_books(self):
        return db_manager.execute_query(
            """SELECT BookId AS book_id, BookName AS title, NumStorage AS stock
               FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName""",
            (LOW_STOCK_THRESHOLD,))

    def get_system_statistics(self):
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": _scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "low_stock": self.get_low_stock_books(),
            "circulation": self.get_circulation_frequency(),
        }

    def get_active_loans(self):
        rows = db_manager.execute_query(
            """SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime
               FROM user_book ub
               JOIN user u ON u.StudentId = ub.StudentId
               JOIN book b ON b.BookId = ub.BookId
               WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId""")
        for row in rows:
            row["due_date"], row["overdue"] = compute_due(row["BorrowTime"])
        return rows

    def get_reservation_queue(self):
        return db_manager.execute_query(
            """SELECT ub.BookId, b.BookName, ub.BookingState AS queue_position,
                      ub.StudentId, u.Name, ub.BorrowTime AS requested
               FROM user_book ub
               JOIN user u ON u.StudentId = ub.StudentId
               JOIN book b ON b.BookId = ub.BookId
               WHERE ub.BorrowState = 0 AND ub.BookingState > 0
               ORDER BY ub.BookId, ub.BookingState""")

    def get_book_status(self, book_id):
        bid = clean_text(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        loans = db_manager.execute_query(
            """SELECT ub.StudentId, u.Name, ub.BorrowTime
               FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId
               WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime""", (bid,))
        for loan in loans:
            loan["due_date"], loan["overdue"] = compute_due(loan["BorrowTime"])
        reservations = db_manager.execute_query(
            """SELECT ub.StudentId, u.Name, ub.BookingState AS queue_position
               FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId
               WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0
               ORDER BY ub.BookingState""", (bid,))
        total_loans = _scalar(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "total_loans_ever": total_loans,
        }


query_service = QueryService()
