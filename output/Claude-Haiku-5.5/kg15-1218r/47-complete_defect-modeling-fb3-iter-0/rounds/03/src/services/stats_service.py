"""System-wide statistics and chart generation."""
from datetime import datetime

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_operation


class StatsService:
    """Aggregated statistics for administrators."""

    def get_summary(self):
        return {
            "total_books": db_manager.scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": db_manager.scalar("SELECT COUNT(*) AS c FROM user"),
            "total_copies": db_manager.scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": db_manager.scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "active_loans": db_manager.scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": db_manager.scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose current available stock is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow, NumStorage FROM book "
            "WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books with their circulation counts, sorted by frequency (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )

    def generate_charts(self):
        """Generate PNG charts in data/charts. Returns a list of saved file paths."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        paths = []

        frequency = [r for r in self.get_circulation_frequency() if r["Times"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                [str(r["BookName"])[:20] for r in frequency],
                [r["Times"] for r in frequency],
                "Top circulated books",
                f"circulation_bar_{stamp}.png",
            )
            if path:
                paths.append(path)

        categories = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total "
            "FROM book GROUP BY Category ORDER BY Total DESC"
        )
        if categories:
            path = chart_generator.pie_chart(
                [r["Category"] for r in categories],
                [r["Total"] for r in categories],
                "Book distribution by category",
                f"category_pie_{stamp}.png",
            )
            if path:
                paths.append(path)

        summary = self.get_summary()
        loaned = max(summary["total_copies"] - summary["available_copies"], 0)
        if summary["total_copies"] > 0:
            path = chart_generator.pie_chart(
                ["Available", "On loan"],
                [summary["available_copies"], loaned],
                "Copy status",
                f"copy_status_pie_{stamp}.png",
            )
            if path:
                paths.append(path)

        log_operation("CHARTS", auth_service.actor_id(), f"generated {len(paths)} chart(s)")
        return paths


stats_service = StatsService()
