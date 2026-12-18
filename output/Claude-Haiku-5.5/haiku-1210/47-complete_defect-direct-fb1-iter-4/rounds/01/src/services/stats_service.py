"""System-wide statistics for administrators."""

from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager


class StatsService:
    """Aggregated figures used by the statistics screens and charts."""

    def get_overview(self):
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.get_active_loans_count(),
            "reservations": borrow_service.get_reservation_count(),
            "total_stock": book_service.get_total_stock(),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (most first)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS Times FROM book b "
                "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        from utils.chart_generator import chart_generator
        return chart_generator.generate_all_charts()

    def cleanup_charts(self, keep=20):
        from utils.chart_generator import chart_generator
        return chart_generator.cleanup_old_charts(keep)


stats_service = StatsService()
