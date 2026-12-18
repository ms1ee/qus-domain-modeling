"""System-wide statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Read-only statistics over the library database."""

    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        value = rows[0]["c"] if rows else 0
        return int(value or 0)

    def get_summary(self):
        """Return totals for books, users, active loans and active reservations."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return book_service.get_low_stock_books(threshold)

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookName AS BookName, b.BookId AS BookId, COUNT(ub.id) AS Times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Total DESC"
            )
        except DatabaseError:
            return []

    def get_copy_status(self):
        """Return available vs on-loan copy counts."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumStorage), 0) AS total, COALESCE(SUM(NumCanBorrow), 0) AS available FROM book"
            )
        except DatabaseError:
            return None
        total = int(rows[0]["total"] or 0)
        available = int(rows[0]["available"] or 0)
        return {"available": available, "on_loan": max(total - available, 0)}

    def generate_charts(self):
        """Create bar and pie charts (PNG in data/charts). Returns a list of created paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["BookName"] for row in frequency],
                [int(row["Times"]) for row in frequency],
                "Top 10 most circulated books",
                "circulation_bar",
            )
            paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["Category"] for row in categories],
                [int(row["Total"]) for row in categories],
                "Book distribution by category",
                "category_pie",
            )
            paths.append(path)
        status = self.get_copy_status()
        if status:
            path = chart_generator.generate_pie_chart(
                ["Available", "On loan"],
                [status["available"], status["on_loan"]],
                "Copy availability",
                "availability_pie",
            )
            paths.append(path)
        return [p for p in paths if p]


stats_service = StatsService()
