"""System-wide statistics and chart generation."""
from config import settings
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    def get_summary(self):
        return {
            "books": book_service.count_books(),
            "users": user_service.count_users(),
            "active_loans": borrow_service.count_active_loans_total(),
            "reservations": borrow_service.count_reservations_total(),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books(settings.LOW_STOCK_THRESHOLD)

    def get_circulation_frequency(self, limit=None):
        """Rows of {BookId, BookName, Times} sorted by circulation frequency (descending)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.RecordId) AS Times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC")
        return rows[:limit] if limit else rows

    def get_category_distribution(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, COUNT(*) AS Total "
            "FROM book GROUP BY 1 ORDER BY Total DESC")
        return [(row["Category"], int(row["Total"])) for row in rows]

    def generate_charts(self):
        """Create the statistical charts (PNG files under data/charts). Returns saved paths."""
        paths = []
        frequency = [(r["BookName"], int(r["Times"])) for r in self.get_circulation_frequency(limit=10)
                     if int(r["Times"]) > 0]
        path = chart_generator.bar_chart_circulation(frequency)
        if path:
            paths.append(path)
        path = chart_generator.pie_chart_categories(self.get_category_distribution())
        if path:
            paths.append(path)
        stock = [(b.book_name, b.num_storage) for b in book_service.get_all_books()[:15]]
        path = chart_generator.bar_chart_stock(stock)
        if path:
            paths.append(path)
        chart_generator.clear_old_charts()
        return paths


stats_service = StatsService()
