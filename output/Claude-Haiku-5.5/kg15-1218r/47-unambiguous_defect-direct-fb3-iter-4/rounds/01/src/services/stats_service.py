"""System-wide statistics and chart data preparation."""

from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Computes statistics from database query results."""

    def get_summary(self):
        overdue_cutoff = (date.today() - timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        total_copies = int(db_manager.scalar("SELECT COALESCE(SUM(NumStorage), 0) AS value FROM book"))
        available = int(db_manager.scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS value FROM book"))
        return {
            "total_titles": int(db_manager.scalar("SELECT COUNT(*) AS value FROM book")),
            "total_copies": total_copies,
            "available_copies": available,
            "total_users": int(db_manager.scalar("SELECT COUNT(*) AS value FROM user")),
            "current_loans": int(db_manager.scalar(
                "SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1")),
            "reservations": int(db_manager.scalar(
                "SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 0 AND BookingState > 0")),
            "overdue_loans": int(db_manager.scalar(
                "SELECT COUNT(*) AS value FROM user_book WHERE BorrowState = 1 AND BorrowTime < ?",
                (overdue_cutoff,))),
        }

    def get_insufficient_stock_books(self):
        """Books with stock below the low-stock threshold (title and current stock)."""
        return book_service.get_insufficient_books(LOW_STOCK_THRESHOLD)

    def get_circulation_frequency(self):
        """All books sorted by how often they have been circulated (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
        )

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (availability). Returns paths."""
        paths = []
        stamp = chart_generator.timestamp()

        frequency = [row for row in self.get_circulation_frequency()[:10] if int(row["Frequency"]) > 0]
        if frequency:
            labels = [f"{row['BookName'][:15]} ({row['BookId']})" for row in frequency]
            values = [int(row["Frequency"]) for row in frequency]
            path = chart_generator.generate_bar_chart(
                labels, values, "Top Circulated Books", f"circulation_frequency_{stamp}.png")
            if path:
                paths.append(path)

        summary = self.get_summary()
        on_loan = summary["total_copies"] - summary["available_copies"]
        if summary["total_copies"] > 0:
            path = chart_generator.generate_pie_chart(
                ["Available", "On loan"],
                [summary["available_copies"], on_loan],
                "Copies: Available vs On Loan",
                f"availability_{stamp}.png",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
