"""System-wide statistics for administrators."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import db_manager
from utils.date_utils import is_overdue


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    return int(rows[0]["cnt"] or 0)


class StatsService:
    """Computes totals, low-stock lists and circulation frequency."""

    def get_summary(self):
        overdue_rows = db_manager.execute_query("SELECT BorrowTime FROM user_book WHERE BorrowState = 1")
        return {
            "total_books": _scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
            "available_copies": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": sum(1 for r in overdue_rows if is_overdue(r["BorrowTime"])),
            "reservations": _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"),
        }

    def get_status_counts(self):
        return {
            "available": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book"),
            "on_loan": _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "reserved": _scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self):
        """Books whose stock quantity is below the warning threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        """Books sorted by circulation frequency (loans plus returns), highest first."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
        )


stats_service = StatsService()
