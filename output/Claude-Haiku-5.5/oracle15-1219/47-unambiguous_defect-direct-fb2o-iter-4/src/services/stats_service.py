"""System-wide statistics for administrators."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager


class StatsService:
    def _count(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"]) if rows else 0

    def get_totals(self):
        return {
            "books": self._count("SELECT COUNT(*) AS cnt FROM book"),
            "users": self._count("SELECT COUNT(*) AS cnt FROM user"),
        }

    def get_active_loan_count(self):
        return self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")

    def get_reservation_count(self):
        return self._count("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")

    def get_overdue_count(self):
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return self._count(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
            (cutoff,),
        )

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (int(threshold),),
        )

    def get_circulation_frequency(self):
        """Books sorted by how often they have been circulated (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY frequency DESC, b.BookName"
        )

    def get_summary(self):
        totals = self.get_totals()
        copies = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumStorage), 0) AS total, COALESCE(SUM(NumCanBorrow), 0) AS available "
            "FROM book"
        )
        total_copies = int(copies[0]["total"]) if copies else 0
        available = int(copies[0]["available"]) if copies else 0
        return {
            "books": totals["books"],
            "users": totals["users"],
            "copies": total_copies,
            "available": available,
            "loans": self.get_active_loan_count(),
            "reservations": self.get_reservation_count(),
            "overdue": self.get_overdue_count(),
        }


stats_service = StatsService()
