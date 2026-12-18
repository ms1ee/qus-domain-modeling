"""Statistics service: overview numbers, low stock, circulation frequency and charts."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, db_safe


def _scalar(sql):
    return int(db_manager.execute_query(sql)[0]["c"])


class StatsService:
    @db_safe(None)
    def get_overview(self):
        return {
            "total_books": _scalar("SELECT COUNT(*) AS c FROM book"),
            "total_copies": _scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": _scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "total_users": _scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": _scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": _scalar("SELECT COUNT(*) AS c FROM user_book "
                                    "WHERE BorrowState = 0 AND BookingState > 0"),
        }

    @db_safe(None)
    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    @db_safe(None)
    def get_circulation_frequency(self):
        """Books sorted by number of times they were borrowed (most first)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")

    @db_safe(None)
    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS c "
            "FROM book GROUP BY category ORDER BY c DESC")

    @db_safe([])
    def generate_charts(self):
        """Generate bar and pie charts as PNG files under data/charts. Returns the paths."""
        paths = []
        frequency = (self.get_circulation_frequency() or [])[:10]
        path = chart_generator.generate_bar_chart(
            [row["BookName"][:18] for row in frequency],
            [row["times"] for row in frequency],
            "Top Books by Circulation Frequency",
            "circulation_bar",
        )
        paths.append(path)
        categories = self.get_category_distribution() or []
        path = chart_generator.generate_pie_chart(
            [row["category"] for row in categories],
            [row["c"] for row in categories],
            "Book Distribution by Category",
            "category_pie",
        )
        paths.append(path)
        low = (self.get_low_stock_books() or [])[:10]
        path = chart_generator.generate_bar_chart(
            [row["BookName"][:18] for row in low],
            [row["NumStorage"] for row in low],
            f"Low Stock Books (stock < {LOW_STOCK_THRESHOLD})",
            "low_stock_bar",
        )
        paths.append(path)
        return [p for p in paths if p]


stats_service = StatsService()
