"""System-wide statistics and chart generation."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatisticsService:
    """Aggregated figures for administrators."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["value"] if rows else 0

    def get_overview(self):
        """Return a dict of totals, low-stock books and circulation frequency, or None on error."""
        cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS value FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS value FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS value FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS value FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1"),
                "overdue_loans": self._scalar(
                    "SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                    (cutoff,)),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS value FROM user_book WHERE BookingState > 0"),
                "low_stock": db_manager.execute_query(
                    "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                    "ORDER BY NumStorage, BookName", (LOW_STOCK_THRESHOLD,)),
                "frequency": db_manager.execute_query(
                    "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS times FROM book b "
                    "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                    "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                    "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"),
            }
        except DatabaseError:
            return None

    def generate_charts(self):
        """Create statistical PNG charts in the chart directory. Returns the saved paths."""
        data = self.get_overview()
        if data is None:
            return []
        paths = []
        top = [row for row in data["frequency"] if row["times"] > 0][:10]
        if top:
            path = chart_generator.bar_chart(
                "Top 10 Books by Circulation Frequency",
                [row["BookName"] for row in top], [row["times"] for row in top],
                "Book", "Times circulated", prefix="circulation_bar")
            if path:
                paths.append(path)
        on_loan = data["total_copies"] - data["available_copies"]
        path = chart_generator.pie_chart(
            "Copy Status: On Shelf vs On Loan",
            ["On shelf", "On loan"], [data["available_copies"], on_loan], prefix="copy_status_pie")
        if path:
            paths.append(path)
        if data["low_stock"]:
            path = chart_generator.bar_chart(
                f"Low Stock Books (fewer than {LOW_STOCK_THRESHOLD} copies)",
                [row["BookName"] for row in data["low_stock"]],
                [row["NumStorage"] for row in data["low_stock"]],
                "Book", "Copies in stock", prefix="low_stock_bar")
            if path:
                paths.append(path)
        return paths


statistics_service = StatisticsService()
