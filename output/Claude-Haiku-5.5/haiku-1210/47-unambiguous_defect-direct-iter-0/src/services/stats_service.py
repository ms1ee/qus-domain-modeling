"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Aggregated statistics for administrators."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        value = list(rows[0].values())[0]
        return int(value or 0)

    def get_summary(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "low_stock": db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            ),
            "circulation": self.circulation_frequency(),
        }

    def circulation_frequency(self):
        """Books sorted by how many times they have been circulated (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COALESCE(SUM(CASE WHEN ub.BorrowState = 1 "
            "OR ub.ReturnTime IS NOT NULL THEN 1 ELSE 0 END), 0) AS Times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookId"
        )

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns saved PNG paths."""
        paths = []
        circulation = [row for row in self.circulation_frequency() if int(row["Times"]) > 0][:10]
        if circulation:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in circulation],
                [int(row["Times"]) for row in circulation],
                "Top Circulated Books",
                "circulation_bar",
            )
            if path:
                paths.append(path)

        categories = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS cat, COUNT(*) AS cnt "
            "FROM book GROUP BY cat ORDER BY cat"
        )
        if categories:
            path = chart_generator.pie_chart(
                [row["cat"] for row in categories],
                [int(row["cnt"]) for row in categories],
                "Book Distribution by Category",
                "category_pie",
            )
            if path:
                paths.append(path)

        totals = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumCanBorrow), 0) AS available, COALESCE(SUM(NumStorage), 0) AS total FROM book"
        )
        if totals:
            available = int(totals[0]["available"])
            total = int(totals[0]["total"])
            path = chart_generator.pie_chart(
                ["Available", "On loan"],
                [available, max(total - available, 0)],
                "Copies Available vs On Loan",
                "availability_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
