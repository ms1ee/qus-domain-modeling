"""Statistics service: system overview, circulation frequency and charts."""
from datetime import date

from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import due_date_for
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation


def _short(text, limit=18):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


class StatsService:
    """Read-only statistics for administrators."""

    @staticmethod
    def _scalar(sql):
        rows = db_manager.execute_query(sql)
        return int(rows[0]["cnt"]) if rows else 0

    def get_overview(self):
        """Totals, low-stock books, circulation frequency and overdue count (or None)."""
        try:
            total_books = self._scalar("SELECT COUNT(*) AS cnt FROM book")
            total_users = self._scalar("SELECT COUNT(*) AS cnt FROM user")
            active_loans = self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")
            active_reservations = self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")
            low_stock = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookId",
                (LOW_STOCK_THRESHOLD,),
            )
            circulation = db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.StudentId) AS Times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookId"
            )
            loan_rows = db_manager.execute_query(
                "SELECT BorrowTime FROM user_book WHERE BorrowState = 1"
            )
        except DatabaseError:
            return None
        today = date.today()
        overdue = 0
        for row in loan_rows:
            due = due_date_for(row["BorrowTime"])
            if due and today > due:
                overdue += 1
        return {
            "total_books": total_books,
            "total_users": total_users,
            "active_loans": active_loans,
            "overdue_loans": overdue,
            "active_reservations": active_reservations,
            "low_stock": low_stock,
            "circulation": circulation,
        }

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS Total "
                "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY Total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns saved PNG paths."""
        try:
            circulation = db_manager.execute_query(
                "SELECT b.BookName AS BookName, COUNT(ub.StudentId) AS Times FROM book b "
                "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName LIMIT 10"
            )
            stock = db_manager.execute_query(
                "SELECT BookName, NumStorage FROM book ORDER BY NumStorage DESC, BookId LIMIT 10"
            )
        except DatabaseError:
            return []
        categories = self.get_category_distribution()
        paths = []
        if circulation:
            paths.append(chart_generator.bar_chart(
                [_short(r["BookName"]) for r in circulation],
                [int(r["Times"]) for r in circulation],
                "Top circulation (borrow records per book)",
                "circulation_bar",
            ))
        if categories:
            paths.append(chart_generator.pie_chart(
                [r["Category"] for r in categories],
                [int(r["Total"]) for r in categories],
                "Book distribution by category",
                "category_pie",
            ))
        if stock:
            paths.append(chart_generator.bar_chart(
                [_short(r["BookName"]) for r in stock],
                [int(r["NumStorage"] or 0) for r in stock],
                "Stock quantity of top books",
                "stock_bar",
            ))
        saved = [p for p in paths if p]
        chart_generator.cleanup_old_charts()
        log_operation("CHARTS", "admin", f"generated={len(saved)}")
        return saved


stats_service = StatsService()
