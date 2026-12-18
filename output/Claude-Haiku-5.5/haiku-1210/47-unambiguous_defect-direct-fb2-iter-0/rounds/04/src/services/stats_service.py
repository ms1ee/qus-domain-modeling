"""System statistics and chart data."""
from config.settings import BUSINESS_RULES
from services.borrow_service import borrow_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, safe_operation


class StatsService:
    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["n"] or 0) if rows else 0

    @safe_operation(mode="none")
    def get_summary(self):
        overdue = sum(1 for loan in borrow_service.get_active_loans() if loan["Overdue"])
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS n FROM book"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS n FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS n FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS n FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1"),
            "overdue_loans": overdue,
            "active_reservations": self._scalar("SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0"),
        }

    @safe_operation(mode="list")
    def get_low_stock_books(self, threshold=None):
        limit = BUSINESS_RULES["low_stock_threshold"] if threshold is None else threshold
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
            "WHERE NumStorage < ? ORDER BY NumStorage, BookName", (limit,))

    @safe_operation(mode="list")
    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName")

    @safe_operation(mode="list")
    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COALESCE(SUM(NumStorage), 0) AS total "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY total DESC")

    @safe_operation(mode="list")
    def generate_charts(self):
        """Create bar and pie charts. Returns a list of saved PNG paths."""
        paths = []
        frequency = [row for row in self.get_circulation_frequency() if row["times"] > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                {row["BookId"]: row["times"] for row in frequency},
                "Top circulated books", name="circulation_frequency",
                x_label="Book ID", y_label="Times borrowed")
            if path:
                paths.append(path)
        distribution = self.get_category_distribution()
        path = chart_generator.pie_chart(
            {row["Category"]: row["total"] for row in distribution},
            "Stock distribution by category", name="category_distribution")
        if path:
            paths.append(path)
        summary = self.get_summary() or {}
        if summary:
            loaned = max(summary["total_copies"] - summary["available_copies"], 0)
            path = chart_generator.pie_chart(
                {"Available": summary["available_copies"], "On loan": loaned},
                "Copy status", name="copy_status")
            if path:
                paths.append(path)
        return paths


stats_service = StatsService()
