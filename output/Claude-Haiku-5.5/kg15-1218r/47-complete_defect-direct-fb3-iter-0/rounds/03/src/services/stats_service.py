"""Statistics service: system summary, low-stock list, circulation ranking and charts."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    """Aggregates circulation and inventory statistics."""

    @staticmethod
    def _count_records(where):
        return db_manager.execute_query(f"SELECT COUNT(*) AS c FROM user_book WHERE {where}")[0]["c"]

    def system_summary(self):
        """Totals for books, users, active loans and reservations."""
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": self._count_records("BorrowState = 1"),
            "active_reservations": self._count_records("BorrowState = 0 AND BookingState > 0"),
        }

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return book_service.get_low_stock_books(threshold)

    def circulation_frequency(self):
        """Books ranked by number of circulations (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Circulations "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Circulations DESC, b.BookName ASC"
        )

    def generate_charts(self):
        """Generate PNG charts from database results; returns the list of saved paths."""
        paths = []
        ranking = [row for row in self.circulation_frequency() if row["Circulations"] > 0][:10]
        if ranking:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in ranking],
                [row["Circulations"] for row in ranking],
                "Top circulated books",
                name="circulation_bar",
                xlabel="Book",
                ylabel="Times circulated",
            )
            if path:
                paths.append(path)
        categories = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, SUM(NumStorage) AS Total FROM book "
            "GROUP BY COALESCE(Category, 'Uncategorized') HAVING SUM(NumStorage) > 0 ORDER BY Total DESC"
        )
        if categories:
            path = chart_generator.pie_chart(
                [row["Category"] for row in categories],
                [row["Total"] for row in categories],
                "Book stock by category",
                name="category_pie",
            )
            if path:
                paths.append(path)
        totals = db_manager.execute_query(
            "SELECT COALESCE(SUM(NumStorage), 0) AS total, COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
        )[0]
        if totals["total"] > 0:
            on_loan = totals["total"] - totals["available"]
            path = chart_generator.pie_chart(
                ["Available", "On loan"],
                [totals["available"], on_loan],
                "Copies available vs. on loan",
                name="inventory_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
