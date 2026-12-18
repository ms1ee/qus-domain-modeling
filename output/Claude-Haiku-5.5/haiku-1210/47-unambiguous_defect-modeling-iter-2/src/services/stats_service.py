"""System-wide statistics for administrators."""
from utils.chart_generator import chart_generator
from utils.database import db_manager
from services.book_service import book_service
from services.borrow_service import borrow_service


class StatsService:
    """Aggregates counts, low-stock lists, circulation frequency, and charts."""

    def get_overview(self) -> dict:
        books = db_manager.execute_query(
            "SELECT COUNT(*) AS total, COALESCE(SUM(NumStorage), 0) AS copies FROM book")[0]
        users = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")[0]
        return {
            "total_books": books["total"],
            "total_copies": books["copies"],
            "total_users": users["total"],
            "active_loans": borrow_service.count_active_loans(),
            "active_reservations": borrow_service.count_active_reservations(),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self) -> list:
        """Books sorted by how often they have been circulated (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ur.StudentId) AS Times "
            "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId AND ur.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC"
        )

    def generate_charts(self) -> list:
        return chart_generator.generate_statistics_charts()


stats_service = StatsService()
