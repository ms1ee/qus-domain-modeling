"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.common import guarded
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    @staticmethod
    def _count(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["c"] or 0) if rows else 0

    @guarded("optional")
    def get_summary(self):
        return {
            "total_books": self._count("SELECT COUNT(*) AS c FROM book"),
            "total_copies": self._count("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "total_users": self._count("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    @guarded("list")
    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName AS book_name, BookId AS book_id, NumStorage AS num_storage FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (int(threshold),),
        )

    @guarded("list")
    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookName AS book_name, b.BookId AS book_id, COUNT(ub.Id) AS times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    @guarded("list")
    def generate_charts(self):
        """Create bar and pie charts from database results; returns saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["book_name"] for row in frequency],
                [row["times"] for row in frequency],
                "Top circulated books",
                prefix="circulation_bar",
                ylabel="Times borrowed",
            )
            if path:
                paths.append(path)
        categories = db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, COUNT(*) AS c "
            "FROM book GROUP BY category ORDER BY c DESC"
        )
        if categories:
            path = chart_generator.pie_chart(
                [row["category"] for row in categories],
                [row["c"] for row in categories],
                "Book collection by category",
                prefix="category_pie",
            )
            if path:
                paths.append(path)
        states = {
            "On loan": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "Reserved": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
            "Returned": self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 "
                                    "AND BookingState = 0 AND ReturnTime IS NOT NULL"),
        }
        path = chart_generator.pie_chart(list(states.keys()), list(states.values()),
                                         "Circulation status", prefix="circulation_status_pie")
        if path:
            paths.append(path)
        return paths


statistics_service = StatisticsService()
