"""System-wide statistics for administrators."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager


class StatsService:
    def get_system_stats(self):
        """Return a dict with totals, loans, reservations, low stock and circulation data."""
        try:
            copies = db_manager.execute_query("SELECT COALESCE(SUM(NumStorage), 0) AS t FROM book")[0]["t"]
        except DatabaseError:
            copies = 0
        return {
            "total_books": book_service.count_books(),
            "total_copies": int(copies or 0),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.count_active_loans(),
            "overdue_loans": borrow_service.count_overdue_loans(),
            "active_reservations": borrow_service.count_active_reservations(),
            "low_stock": book_service.get_low_stock_books(),
            "circulation": book_service.get_circulation_frequency(),
        }


stats_service = StatsService()
