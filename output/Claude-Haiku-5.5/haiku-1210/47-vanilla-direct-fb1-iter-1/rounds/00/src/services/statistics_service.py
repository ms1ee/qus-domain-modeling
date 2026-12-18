"""System-wide statistics and chart generation."""
from datetime import date, datetime

from config.settings import LOW_STOCK_THRESHOLD
from services.book_service import book_service
from services.borrow_service import due_date_of
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


def _shorten(text, length=20):
    text = str(text)
    return text if len(text) <= length else text[: length - 3] + "..."


class StatisticsService:
    """Aggregates system data for administrators."""

    def get_summary(self):
        try:
            def count(sql):
                return db_manager.execute_query(sql)[0]["total"]

            return {
                "total_books": count("SELECT COUNT(*) AS total FROM book"),
                "total_users": count("SELECT COUNT(*) AS total FROM user"),
                "active_loans": count("SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1"),
                "reservations": count("SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0"),
            }
        except DatabaseError:
            return None

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return book_service.low_stock_books(threshold)

    def get_circulation_frequency(self):
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COUNT(ub.BookId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return None

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total FROM book "
                "GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Total DESC"
            )
        except DatabaseError:
            return None

    def get_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except DatabaseError:
            return None
        today = date.today()
        for row in rows:
            due = due_date_of(row["BorrowTime"])
            row["DueDate"] = due.isoformat()
            row["Overdue"] = today > due
            row["Status"] = "OVERDUE" if today > due else "On time"
        return rows

    def generate_charts(self):
        """Create a bar chart (top circulated books) and a pie chart (category share)."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        paths = []
        frequency = self.get_circulation_frequency() or []
        top = [row for row in frequency if row["Times"] > 0][:10]
        if top:
            paths.append(chart_generator.generate_bar_chart(
                [_shorten(row["BookName"]) for row in top],
                [row["Times"] for row in top],
                "Top 10 most circulated books",
                f"circulation_frequency_{stamp}.png",
            ))
        distribution = self.get_category_distribution() or []
        if distribution:
            paths.append(chart_generator.generate_pie_chart(
                [row["Category"] for row in distribution],
                [row["Total"] for row in distribution],
                "Book distribution by category",
                f"category_distribution_{stamp}.png",
            ))
        return [path for path in paths if path]


statistics_service = StatisticsService()
