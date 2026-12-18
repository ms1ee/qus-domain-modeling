"""System-wide statistics and chart generation."""

from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatisticsService:
    """Aggregates figures for the administrator statistics screens."""

    def get_overview(self) -> dict:
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "active_loans": borrow_service.count_active_loans(),
            "active_reservations": borrow_service.count_active_reservations(),
            "low_stock": book_service.get_low_stock_books(),
        }

    def get_circulation_frequency(self, limit: int | None = None) -> list[dict]:
        """Books ranked by number of circulations (highest first)."""
        sql = ("SELECT ub.BookId AS BookId, b.BookName AS BookName, COUNT(*) AS Times "
               "FROM user_book ub JOIN book b ON ub.BookId = b.BookId "
               "WHERE ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL "
               "GROUP BY ub.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC")
        params: tuple = ()
        if limit:
            sql += " LIMIT ?"
            params = (limit,)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_category_distribution(self) -> list[dict]:
        sql = ("SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
               "COUNT(*) AS Total FROM book GROUP BY 1 ORDER BY Total DESC")
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def get_stock_overview(self, limit: int = 30) -> list[dict]:
        try:
            return db_manager.execute_query(
                "SELECT BookName, NumStorage FROM book ORDER BY NumStorage DESC, BookName LIMIT ?", (limit,)
            )
        except DatabaseError:
            return []

    def generate_charts(self) -> list[str]:
        """Generate the stock, category and circulation charts. Returns saved file paths."""
        candidates = (
            chart_generator.generate_stock_bar_chart(self.get_stock_overview()),
            chart_generator.generate_category_pie_chart(self.get_category_distribution()),
            chart_generator.generate_circulation_bar_chart(self.get_circulation_frequency()),
        )
        return [path for path in candidates if path]


statistics_service = StatisticsService()
