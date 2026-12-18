"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, DatabaseError


class StatsService:
    def _count(self, sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["cnt"]) if rows else 0

    def get_overview(self):
        """Return totals for books, users, current loans and reservations."""
        try:
            return {
                "total_books": self._count("SELECT COUNT(*) AS cnt FROM book"),
                "total_users": self._count("SELECT COUNT(*) AS cnt FROM user"),
                "current_loans": self._count(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "current_reservations": self._count(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            }
        except DatabaseError:
            return {"total_books": 0, "total_users": 0, "current_loans": 0, "current_reservations": 0}

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName", (threshold,))
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Books sorted by number of times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC")
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS cnt "
                "FROM book GROUP BY COALESCE(NULLIF(Category, ''), 'Uncategorized') ORDER BY cnt DESC")
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate circulation bar chart and category pie chart; return saved PNG paths."""
        paths = []
        freq = self.get_circulation_frequency()[:10]
        bar_path = chart_generator.bar_chart(
            [str(r["BookName"])[:20] for r in freq],
            [int(r["Times"]) for r in freq],
            "Top 10 Books by Circulation",
            "circulation_bar",
        )
        if bar_path:
            paths.append(bar_path)
        dist = self.get_category_distribution()
        pie_path = chart_generator.pie_chart(
            [str(r["Category"]) for r in dist],
            [int(r["cnt"]) for r in dist],
            "Book Distribution by Category",
            "category_pie",
        )
        if pie_path:
            paths.append(pie_path)
        return paths


stats_service = StatsService()
