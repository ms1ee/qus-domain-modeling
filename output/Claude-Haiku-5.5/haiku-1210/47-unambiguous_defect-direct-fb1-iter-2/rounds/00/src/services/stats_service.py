"""System statistics and chart generation."""
from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.system_service import system_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    def get_overview(self):
        def count(sql, params=()):
            rows = db_manager.execute_query(sql, params)
            return rows[0]["cnt"] if rows else 0

        return {
            "total_books": count("SELECT COUNT(*) AS cnt FROM book"),
            "total_users": count("SELECT COUNT(*) AS cnt FROM user"),
            "active_loans": count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
            "reservations": count("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"),
            "overdue_loans": count(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1 AND BorrowTime < date('now', ?)",
                (f"-{LOAN_PERIOD_DAYS} days",),
            ),
        }

    def get_low_stock_books(self):
        return book_service.get_low_stock_books(LOW_STOCK_THRESHOLD)

    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.StudentId) AS Frequency "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId "
            "AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName ASC"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS Count "
            "FROM book GROUP BY COALESCE(NULLIF(Category, ''), 'Uncategorized') ORDER BY Count DESC"
        )

    def generate_charts(self):
        """Create the circulation bar chart and category pie chart. Returns saved PNG paths."""
        system_service.clean_old_charts()
        paths = []
        frequency = [r for r in self.get_circulation_frequency() if r["Frequency"] > 0][:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [r["BookName"] for r in frequency],
                [r["Frequency"] for r in frequency],
                "Top circulated books",
                "circulation_bar",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [r["Category"] for r in categories],
                [r["Count"] for r in categories],
                "Book distribution by category",
                "category_pie",
            )
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
