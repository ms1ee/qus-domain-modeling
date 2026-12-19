"""System-wide statistics and chart data generation."""
from services.book_service import book_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    @staticmethod
    def _scalar(sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
            return int(rows[0]["c"] or 0) if rows else 0
        except DatabaseError:
            return 0

    def get_circulation_frequency(self):
        """Books with their circulation counts, sorted by frequency (descending)."""
        sql = (
            "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(r.RecordId) AS times "
            "FROM book b LEFT JOIN user_book r ON r.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        """(category, count) pairs for all books."""
        sql = (
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, COUNT(*) AS c "
            "FROM book GROUP BY category ORDER BY c DESC"
        )
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def get_summary(self):
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "low_stock": [{"title": b.bookName, "book_id": b.bookId, "stock": b.numStorage}
                          for b in book_service.get_low_stock_books()],
            "frequency": self.get_circulation_frequency(),
        }

    def generate_charts(self):
        """Create a circulation bar chart and a category pie chart. Returns saved PNG paths."""
        paths = []
        frequency = [(r["title"], r["times"]) for r in self.get_circulation_frequency()[:10]
                     if r["times"] > 0]
        bar_path = chart_generator.generate_circulation_bar_chart(frequency)
        if bar_path:
            paths.append(bar_path)
        categories = [(r["category"], r["c"]) for r in self.get_category_distribution()]
        pie_path = chart_generator.generate_category_pie_chart(categories)
        if pie_path:
            paths.append(pie_path)
        return paths


stats_service = StatsService()
