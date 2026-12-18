"""System statistics and chart generation."""

from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatsService:
    def get_summary(self) -> dict:
        rows = db_manager.execute_query(
            "SELECT (SELECT COUNT(*) FROM book) AS total_books, "
            "(SELECT COUNT(*) FROM user) AS total_users, "
            "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 1) AS active_loans, "
            "(SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0 "
            "AND ReturnTime IS NULL) AS active_reservations"
        )
        if rows:
            return dict(rows[0])
        return {"total_books": 0, "total_users": 0, "active_loans": 0, "active_reservations": 0}

    def get_low_stock_books(self) -> list:
        return book_service.get_low_stock_books()

    def get_circulation_frequency(self) -> list[dict]:
        return db_manager.execute_query(
            "SELECT b.BookId AS book_id, b.BookName AS book_name, COUNT(ur.RecordId) AS frequency "
            "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId AND ur.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY frequency DESC, b.BookName"
        )

    def get_category_distribution(self) -> dict:
        rows = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS total "
            "FROM book GROUP BY category ORDER BY total DESC"
        )
        return {row["category"]: row["total"] for row in rows}

    def generate_charts(self) -> list[str]:
        paths: list[str] = []
        frequency = [row for row in self.get_circulation_frequency() if row["frequency"] > 0][:10]
        if frequency:
            data = {f"{row['book_name']} ({row['book_id']})": row["frequency"] for row in frequency}
            path = chart_generator.generate_bar_chart(
                data, "Top Borrowed Books", "circulation_frequency",
                xlabel="Book", ylabel="Times borrowed",
            )
            if path:
                paths.append(path)
        distribution = self.get_category_distribution()
        if distribution:
            path = chart_generator.generate_pie_chart(distribution, "Book Distribution by Category", "category_distribution")
            if path:
                paths.append(path)
        chart_generator.cleanup_old_charts()
        return paths


stats_service = StatsService()
