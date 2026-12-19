"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    def get_summary(self):
        return {
            "total_books": db_manager.scalar("SELECT COUNT(*) FROM book") or 0,
            "total_users": db_manager.scalar("SELECT COUNT(*) FROM user") or 0,
            "current_loans": db_manager.scalar(
                "SELECT COUNT(*) FROM user_book WHERE BorrowState = 1") or 0,
            "current_reservations": db_manager.scalar(
                "SELECT COUNT(*) FROM user_book WHERE BookingState > 0") or 0,
            "total_copies": db_manager.scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book") or 0,
            "available_copies": db_manager.scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book") or 0,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose currently available stock is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow AS current_stock, NumStorage AS total_stock "
            "FROM book WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many circulation records they have (descending)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS category, COUNT(*) AS total "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY total DESC"
        )

    def generate_charts(self):
        """Generate bar and pie charts. Returns a list of saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            labels = [(row["BookName"] or "")[:20] for row in frequency]
            values = [row["times"] for row in frequency]
            path = chart_generator.generate_bar_chart(
                "Top 10 Books by Circulation Frequency", labels, values, "circulation_bar")
            if path:
                paths.append(path)

        summary = self.get_summary()
        available = int(summary["available_copies"])
        on_loan = max(int(summary["total_copies"]) - available, 0)
        path = chart_generator.generate_pie_chart(
            "Copies: Available vs On Loan", ["Available", "On loan"],
            [available, on_loan], "copy_status_pie")
        if path:
            paths.append(path)

        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                "Book Distribution by Category",
                [row["category"] for row in categories],
                [row["total"] for row in categories], "category_pie")
            if path:
                paths.append(path)
        return paths


statistics_service = StatisticsService()
