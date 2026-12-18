"""System-wide statistics and chart data preparation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatisticsService:
    def __init__(self):
        self.db = db_manager

    def _scalar(self, sql, params=()):
        rows = self.db.execute_query(sql, params)
        if not rows:
            return 0
        return int(list(rows[0].values())[0] or 0)

    def get_summary(self):
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
                "reservations": self._scalar(
                    "SELECT COUNT(*) FROM user_book WHERE BookingState > 0 AND BorrowState = 0"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
            }
        except DatabaseError:
            return {}

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return self.db.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self, limit=None):
        sql = (
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )
        params = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return self.db.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return self.db.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, "
                "COUNT(*) AS Total FROM book GROUP BY 1 ORDER BY Total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (category distribution)."""
        paths = []
        frequency = self.get_circulation_frequency(limit=10)
        if frequency:
            bar_data = {f"{str(row['BookName'])[:18]} ({row['BookId']})": row["Frequency"]
                        for row in frequency}
            path = chart_generator.generate_bar_chart(
                bar_data, "Top 10 Books by Circulation Frequency", "Book", "Times borrowed",
                "circulation_frequency")
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            pie_data = {str(row["Category"]): row["Total"] for row in categories}
            path = chart_generator.generate_pie_chart(
                pie_data, "Book Distribution by Category", "category_distribution")
            if path:
                paths.append(path)
        return paths


statistics_service = StatisticsService()
