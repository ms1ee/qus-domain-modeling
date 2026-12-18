"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_totals(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            "active_loans": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0"),
        }

    def get_low_stock_books(self):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been borrowed (descending)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.LoanId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )
        return rows

    def get_loans_by_category(self):
        return db_manager.execute_query(
            "SELECT COALESCE(b.Category, 'Uncategorized') AS Category, COUNT(*) AS Count "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 GROUP BY Category ORDER BY Count DESC"
        )

    def generate_charts(self):
        """Create a bar chart and a pie chart. Returns a list of saved PNG paths."""
        paths = []
        frequency = self.get_circulation_frequency()
        bar_data = {row["BookId"]: int(row["Times"]) for row in frequency[:10]
                    if int(row["Times"]) > 0}
        bar_path = chart_generator.generate_bar_chart(
            bar_data, "Top 10 Books by Circulation", "circulation_frequency",
            x_label="Book ID", y_label="Times circulated")
        if bar_path:
            paths.append(bar_path)

        pie_data = {row["Category"]: int(row["Count"]) for row in self.get_loans_by_category()}
        pie_path = chart_generator.generate_pie_chart(
            pie_data, "Active Loans by Category", "loans_by_category")
        if pie_path:
            paths.append(pie_path)
        return paths


statistics_service = StatisticsService()
