"""System statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregates database results for the statistics menu and chart generation."""

    def _count(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"]) if rows else 0

    def get_summary(self):
        """Return counts of books, users, active loans and reservations, or None on error."""
        try:
            return {
                "total_books": self._count("SELECT COUNT(*) AS cnt FROM book"),
                "total_users": self._count("SELECT COUNT(*) AS cnt FROM user"),
                "active_loans": self._count(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._count(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            }
        except DatabaseError:
            return None

    def get_insufficient_stock(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold (list of dicts)."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (threshold,))
        except DatabaseError:
            return []
        return [{"book_name": r["BookName"], "book_id": r["BookId"],
                 "stock": int(r["NumStorage"] or 0)} for r in rows]

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.RecordId) AS times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")
        except DatabaseError:
            return []
        return [{"book_id": r["BookId"], "book_name": r["BookName"], "times": int(r["times"])}
                for r in rows]

    def get_category_distribution(self):
        """Return [(category, count)] for the category pie chart."""
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS cnt "
                "FROM book GROUP BY category ORDER BY cnt DESC")
        except DatabaseError:
            return []
        return [(r["category"], int(r["cnt"])) for r in rows]

    def generate_charts(self):
        """Generate PNG charts (circulation bar chart, category pie chart, low-stock bar chart)."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            paths.append(chart_generator.bar_chart(
                [item["book_name"][:20] for item in frequency],
                [item["times"] for item in frequency],
                "Top 10 Books by Circulation Frequency",
                "circulation_frequency"))
        categories = self.get_category_distribution()
        if categories:
            paths.append(chart_generator.pie_chart(
                [c for c, _ in categories], [n for _, n in categories],
                "Book Distribution by Category", "category_distribution"))
        low = self.get_insufficient_stock()
        if low:
            paths.append(chart_generator.bar_chart(
                [item["book_name"][:20] for item in low],
                [item["stock"] for item in low],
                f"Books with Stock Below {LOW_STOCK_THRESHOLD}",
                "low_stock"))
        return [p for p in paths if p]


stats_service = StatsService()
