"""System statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager, guarded


class StatsService:
    """Aggregated statistics for administrators."""

    @guarded(dict)
    def get_summary(self):
        db = db_manager
        available = db.execute_scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book")
        return {
            "total_books": db.execute_scalar("SELECT COUNT(*) FROM book"),
            "total_users": db.execute_scalar("SELECT COUNT(*) FROM user"),
            "active_loans": db.execute_scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "reservations": db.execute_scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
            "total_copies": db.execute_scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "available_copies": available,
        }

    @guarded(list)
    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        rows = db_manager.execute_query(
            "SELECT BookId AS book_id, BookName AS title, NumStorage AS stock FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )
        return rows

    @guarded(list)
    def get_circulation_frequency(self):
        """Books sorted by how many times they were borrowed (highest first)."""
        return db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(ub.rowid) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    @guarded(list)
    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS cnt "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY cnt DESC"
        )

    def generate_charts(self):
        """Create the bar and pie charts. Returns the list of saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [row["title"][:20] for row in frequency],
                [row["times"] for row in frequency],
                "Top circulated books",
                "circulation_frequency",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [row["category"] for row in categories],
                [row["cnt"] for row in categories],
                "Book distribution by category",
                "category_distribution",
            )
            if path:
                paths.append(path)
        summary = self.get_summary()
        if summary and summary.get("total_copies"):
            on_loan = summary["total_copies"] - summary["available_copies"]
            path = chart_generator.generate_pie_chart(
                ["Available", "On loan"],
                [summary["available_copies"], max(on_loan, 0)],
                "Copy availability",
                "copy_status",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
