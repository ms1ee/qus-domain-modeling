"""System-wide statistics and chart generation."""
from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatisticsService:
    """Aggregates figures for administrator dashboards and charts."""

    def _query(self, sql):
        try:
            return db_manager.execute_query(sql)
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        """Circulation counts per book, sorted from most to least circulated."""
        return self._query(
            "SELECT b.BookId, b.BookName, COUNT(ub.Id) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )

    def get_category_distribution(self):
        return self._query(
            "SELECT COALESCE(Category, 'Uncategorised') AS Category, COUNT(*) AS Total "
            "FROM book GROUP BY Category ORDER BY Total DESC"
        )

    def _copy_totals(self):
        rows = self._query("SELECT COALESCE(SUM(NumStorage), 0) AS stock, "
                           "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book")
        if not rows:
            return 0, 0
        return rows[0]["stock"], rows[0]["available"]

    def get_summary(self):
        stock, available = self._copy_totals()
        return {
            "total_books": book_service.count_books(),
            "total_users": user_service.count_users(),
            "total_copies": stock,
            "available_copies": available,
            "on_loan_copies": stock - available,
            "active_loans": borrow_service.count_active_loans(),
            "active_reservations": borrow_service.count_active_reservations(),
            "low_stock": book_service.get_low_stock_books(LOW_STOCK_THRESHOLD),
            "circulation": self.get_circulation_frequency(),
        }

    def generate_charts(self):
        """Create the statistical charts and return the list of PNG paths created."""
        paths = []
        circulation = self.get_circulation_frequency()[:10]
        paths.append(chart_generator.bar_chart(
            [(row["BookName"], row["Times"]) for row in circulation],
            "Top circulated books", "Times borrowed", "circulation_bar",
        ))
        categories = self.get_category_distribution()
        paths.append(chart_generator.bar_chart(
            [(row["Category"], row["Total"]) for row in categories],
            "Books per category", "Number of titles", "category_bar",
        ))
        stock, available = self._copy_totals()
        paths.append(chart_generator.pie_chart(
            [("Available", available), ("On loan", stock - available)],
            "Copy status", "copy_status_pie",
        ))
        return [path for path in paths if path]


statistics_service = StatisticsService()
