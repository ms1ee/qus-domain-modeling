"""System statistics and chart generation service."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, db_safe


class StatisticsService:
    """Provides summary counts, low-stock lists and circulation frequency."""

    @staticmethod
    def _count(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"]) if rows and rows[0]["c"] is not None else 0

    @db_safe(kind="none")
    def get_summary(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
        }

    @db_safe(kind="list")
    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (threshold,))

    @db_safe(kind="list")
    def circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS TimesBorrowed "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY TimesBorrowed DESC, b.BookName")

    @db_safe(kind="list")
    def stock_by_category(self):
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, SUM(NumStorage) AS Total "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') "
            "HAVING SUM(NumStorage) > 0 ORDER BY Total DESC")

    @db_safe(kind="list")
    def generate_charts(self):
        """Generate circulation and stock-distribution charts; return PNG paths."""
        chart_generator.clean_old_charts()
        paths = []
        frequency = (self.circulation_frequency() or [])[:10]
        bar = chart_generator.generate_bar_chart(
            [r["BookName"] for r in frequency], [r["TimesBorrowed"] for r in frequency],
            "Top 10 Books by Circulation", "Book", "Times borrowed", prefix="circulation_bar")
        if bar:
            paths.append(bar)
        categories = self.stock_by_category() or []
        pie = chart_generator.generate_pie_chart(
            [r["Category"] for r in categories], [r["Total"] for r in categories],
            "Stock Distribution by Category", prefix="stock_pie")
        if pie:
            paths.append(pie)
        return paths


statistics_service = StatisticsService()
