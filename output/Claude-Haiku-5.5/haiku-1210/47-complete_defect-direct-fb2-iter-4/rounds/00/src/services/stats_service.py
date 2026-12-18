"""System-wide statistics used by the administrator menus and chart generation."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS
from services.book_service import book_service
from utils.database import db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["c"] if rows else 0

    def get_summary(self):
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "current_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?", (cutoff,)
            ),
            "reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self):
        """All books with their number of loans, most circulated first."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.Id) AS times FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS label, COUNT(*) AS cnt "
            "FROM book GROUP BY label ORDER BY cnt DESC"
        )

    def get_overdue_loans(self):
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 AND u.BorrowTime < ? "
            "ORDER BY u.BorrowTime",
            (cutoff,),
        )


stats_service = StatsService()
