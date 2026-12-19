"""System-wide statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.database import db_manager


class StatsService:
    def _count(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0]["c"] if rows else 0

    def get_summary(self):
        overdue = sum(1 for loan in borrow_service.get_active_loans() if loan["Overdue"])
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "current_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "current_reservations": self._count(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
            "overdue_loans": overdue,
            "low_stock_count": len(self.get_low_stock_books()),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)

    def get_circulation_frequency(self):
        """Books sorted by circulation frequency (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.RecordId) AS Frequency FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, COUNT(*) AS Count "
            "FROM book GROUP BY COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') ORDER BY Count DESC"
        )

    def generate_charts(self):
        """Create bar and pie charts from database data. Returns a list of saved PNG paths."""
        from utils.chart_generator import chart_generator  # lazy import: matplotlib is optional at startup

        paths = []
        freq = self.get_circulation_frequency()[:10]
        path = chart_generator.bar_chart(
            [r["BookName"] for r in freq],
            [r["Frequency"] for r in freq],
            "Top 10 Books by Circulation Frequency",
            "Book",
            "Times circulated",
        )
        if path:
            paths.append(path)

        categories = self.get_category_distribution()
        path = chart_generator.pie_chart(
            [r["Category"] for r in categories],
            [r["Count"] for r in categories],
            "Book Distribution by Category",
        )
        if path:
            paths.append(path)

        stock = [{"BookName": b.book_name, "NumStorage": b.num_storage}
                 for b in book_service.get_all_books()][:15]
        path = chart_generator.bar_chart(
            [r["BookName"] for r in stock],
            [r["NumStorage"] for r in stock],
            "Stock Levels (up to 15 books)",
            "Book",
            "Stock quantity",
        )
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
