"""System-wide statistics and chart data."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    @staticmethod
    def _count(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_summary(self):
        overdue_before = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "overdue_loans": self._count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (overdue_before,)),
        }

    def get_low_stock_books(self):
        return book_service.get_insufficient_stock_books(LOW_STOCK_THRESHOLD)

    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")

    def generate_charts(self):
        paths = []
        paths.append(chart_generator.generate_stock_bar_chart(book_service.get_all_books()))
        paths.append(chart_generator.generate_circulation_bar_chart(self.get_circulation_frequency()))
        totals = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumStorage), 0) AS total, COALESCE(SUM(NumCanBorrow), 0) AS can, "
            "COALESCE(SUM(NumBookinged), 0) AS booked FROM book")
        if totals:
            t = totals[0]
            on_loan = t["total"] - t["can"]
            available = t["can"] - t["booked"]
            paths.append(chart_generator.generate_status_pie_chart(on_loan, available, t["booked"]))
        return [p for p in paths if p]


statistics_service = StatisticsService()
