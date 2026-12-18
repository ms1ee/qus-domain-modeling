"""Query and statistics service for book status, overdue loans and system totals."""

from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import due_date_str, is_overdue
from utils.database import db_manager


class QueryService:
    """Read-only queries used by the query and statistics menus."""

    @staticmethod
    def _scalar(sql, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(rows[0]["c"] or 0)

    def get_book_status(self, book_id):
        """Detailed book info plus current loans and reservation queue. None if not found."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            """
            SELECT ub.StudentId AS StudentId, u.Name AS Name, ub.BorrowTime AS BorrowTime
            FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId
            WHERE ub.BookId = ? AND ub.BorrowState = 1
            ORDER BY ub.BorrowTime
            """,
            (book.book_id,),
        )
        for row in loans:
            row["DueDate"] = due_date_str(row["BorrowTime"])
            row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
        queue = db_manager.execute_query(
            """
            SELECT ub.StudentId AS StudentId, u.Name AS Name, ub.BookingState AS QueueNo
            FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId
            WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0
            ORDER BY ub.BookingState
            """,
            (book.book_id,),
        )
        return {"book": book, "loans": loans, "queue": queue}

    def get_all_active_loans(self):
        """All currently borrowed books with due date and overdue flag."""
        rows = db_manager.execute_query(
            """
            SELECT ub.StudentId AS StudentId, u.Name AS Name, ub.BookId AS BookId,
                   b.BookName AS BookName, ub.BorrowTime AS BorrowTime
            FROM user_book ub
            JOIN user u ON u.StudentId = ub.StudentId
            JOIN book b ON b.BookId = ub.BookId
            WHERE ub.BorrowState = 1
            ORDER BY ub.BorrowTime, ub.StudentId
            """
        )
        for row in rows:
            row["DueDate"] = due_date_str(row["BorrowTime"])
            row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
        return rows

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["Overdue"] == "Yes"]

    def get_system_statistics(self) -> dict:
        """System-wide totals, low-stock books and circulation frequency (descending)."""
        circulation = db_manager.execute_query(
            """
            SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.StudentId) AS Times
            FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId
            GROUP BY b.BookId, b.BookName
            ORDER BY Times DESC, b.BookName
            """
        )
        low_stock = db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
            "overdue_loans": len(self.get_overdue_loans()),
            "low_stock": low_stock,
            "circulation": circulation,
        }


query_service = QueryService()
