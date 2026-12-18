"""System-wide statistics and chart data preparation."""

from config import settings
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Read-only statistics computed from database queries."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "pending_reservations": self._scalar(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
        }

    def get_low_stock_books(self, threshold=None):
        limit = settings.LOW_STOCK_THRESHOLD if threshold is None else threshold
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (limit,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ur.RecordId) AS times "
            "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId "
            "AND ur.BookingState = 0 AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def generate_charts(self):
        """Create statistics charts from database results; return saved PNG paths."""
        paths = []

        frequency = [row for row in self.get_circulation_frequency() if row["times"] > 0][:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"] for row in frequency],
                [row["times"] for row in frequency],
                "Top circulated books",
                filename="circulation_frequency",
                x_label="Book",
                y_label="Times borrowed",
            )
            if path:
                paths.append(path)

        category_rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
            "SUM(NumStorage) AS total FROM book GROUP BY Category HAVING SUM(NumStorage) > 0"
        )
        if category_rows:
            path = chart_generator.generate_pie_chart(
                [row["Category"] for row in category_rows],
                [row["total"] for row in category_rows],
                "Stock distribution by category",
                filename="category_distribution",
            )
            if path:
                paths.append(path)

        status_rows = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, "
            "COALESCE(SUM(NumStorage - NumCanBorrow), 0) AS on_loan FROM book"
        )
        if status_rows:
            available = int(status_rows[0]["available"] or 0)
            on_loan = int(status_rows[0]["on_loan"] or 0)
            path = chart_generator.generate_pie_chart(
                ["Available", "On loan"],
                [available, on_loan],
                "Copy status across the library",
                filename="copy_status",
            )
            if path:
                paths.append(path)

        low_stock = self.get_low_stock_books()
        if low_stock:
            path = chart_generator.generate_bar_chart(
                [row["BookName"] for row in low_stock],
                [row["NumStorage"] for row in low_stock],
                f"Books with stock below {settings.LOW_STOCK_THRESHOLD}",
                filename="low_stock",
                x_label="Book",
                y_label="Stock",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
