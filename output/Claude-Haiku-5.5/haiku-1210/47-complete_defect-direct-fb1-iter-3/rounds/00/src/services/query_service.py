"""Read-only queries and statistics for books, users and circulation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import ACTIVE_RESERVATION_CONDITION, READY_CONDITION, borrow_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class QueryService:
    def _rows(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def _scalar(self, sql, params=()):
        rows = self._rows(sql, params)
        if not rows:
            return 0
        return int(rows[0].get("c") or 0)

    def get_system_counts(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "ready_reservations": self._scalar(
                f"SELECT COUNT(*) AS c FROM user_book WHERE {READY_CONDITION}"
            ),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return self._rows(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books with their number of circulation records, sorted by frequency (descending)."""
        return self._rows(
            "SELECT b.BookId, b.BookName, COUNT(ur.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ur ON ur.BookId = b.BookId "
            "AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )

    def get_category_distribution(self):
        return self._rows(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Titles "
            "FROM book GROUP BY 1 ORDER BY Titles DESC"
        )

    def get_book_status(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        rows = self._rows(
            "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, NumCanBorrow, "
            "NumBookinged FROM book WHERE BookId = ?",
            (bid,),
        )
        if not rows:
            return None
        borrowers = self._rows(
            "SELECT ur.StudentId, u.Name AS UserName, ur.BorrowTime FROM user_book ur "
            "JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime",
            (bid,),
        )
        queue = borrow_service.list_queue(bid)
        times = self._scalar(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
            (bid,),
        )
        return {
            "book": rows[0],
            "borrowers": borrowers,
            "queue": queue,
            "times_circulated": times,
        }

    def get_personal_history(self, student_id):
        return {
            "borrowed": borrow_service.get_active_loans(student_id),
            "returned": borrow_service.get_loan_history(student_id),
            "reservations": borrow_service.get_reservations(student_id),
        }

    def get_statistics(self):
        return {
            "counts": self.get_system_counts(),
            "low_stock": self.get_low_stock_books(),
            "frequency": self.get_circulation_frequency(),
        }


query_service = QueryService()
