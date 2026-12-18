"""System-wide statistics used by the administrator statistics menu and charts."""
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.database import db_manager


class StatsService:
    """Read-only aggregate queries."""

    def get_overview(self):
        def count(sql):
            return db_manager.execute_query(sql)[0]["c"]

        loans = borrow_service.get_active_loans()
        return {
            "total_books": count("SELECT COUNT(*) AS c FROM book"),
            "total_users": count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": len(loans),
            "overdue_loans": sum(1 for loan in loans if loan["Overdue"]),
            "reservations": count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "low_stock_count": len(book_service.get_low_stock_books()),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self):
        """All books with their circulation count, sorted by count (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    def get_category_distribution(self):
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Count "
            "FROM book GROUP BY 1 ORDER BY Count DESC"
        )
        return [(row["Category"], row["Count"]) for row in rows]


stats_service = StatsService()
