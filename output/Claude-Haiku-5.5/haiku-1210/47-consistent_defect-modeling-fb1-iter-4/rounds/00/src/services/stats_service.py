"""System-wide statistics and chart data."""

import datetime

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, db_safe


def _scalar(sql, params=()):
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    return list(rows[0].values())[0] or 0


class StatsService:

    @db_safe(default=None)
    def get_summary(self):
        cutoff = (datetime.date.today() - datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": _scalar("SELECT COUNT(*) FROM book"),
            "total_users": _scalar("SELECT COUNT(*) FROM user"),
            "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "available_copies": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
            "current_loans": _scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "reservations": _scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 "
                                    "AND BookingState > 0"),
            "overdue_loans": _scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1 "
                                     "AND BorrowTime < ?", (cutoff,)),
        }

    @db_safe(default=list)
    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        rows = db_manager.execute_query(
            "SELECT BookId AS book_id, BookName AS title, NumStorage AS stock FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))
        return rows

    @db_safe(default=list)
    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(ub.LoanId) AS count "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY count DESC, b.BookName")
        return rows

    @db_safe(default=dict)
    def get_availability_breakdown(self):
        summary = self.get_summary()
        if not summary:
            return {}
        available = int(summary["available_copies"])
        on_loan = max(int(summary["total_copies"]) - available, 0)
        return {"Available copies": available, "On loan": on_loan}

    @db_safe(default=list)
    def generate_charts(self):
        frequency = self.get_circulation_frequency()[:10]
        pairs = [(row["title"], row["count"]) for row in frequency if row["count"] > 0]
        availability = self.get_availability_breakdown()
        return chart_generator.generate_circulation_charts(pairs, availability)


stats_service = StatsService()
