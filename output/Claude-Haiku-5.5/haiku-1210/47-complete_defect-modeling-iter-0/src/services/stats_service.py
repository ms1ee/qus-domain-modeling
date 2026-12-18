"""System statistics and chart data preparation."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    """Read-only statistics computed from database queries."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"] or 0) if rows else 0

    def get_overview(self):
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0 AND BorrowState = 0"
                ),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS c FROM book"),
            }
        except DatabaseError:
            return {
                "total_books": 0,
                "total_users": 0,
                "active_loans": 0,
                "active_reservations": 0,
                "available_copies": 0,
            }

    def get_low_stock_books(self):
        """Books whose stock quantity is below LOW_STOCK_THRESHOLD."""
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_circulation_frequency(self, limit=None):
        """Books sorted by circulation count (highest first). Each item: BookId, BookName, Times."""
        sql = (
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.RecordId) AS Times "
            "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName ASC"
        )
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, COUNT(*) AS c "
                "FROM book GROUP BY 1 ORDER BY c DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Create bar and pie charts in data/charts. Returns the list of saved file paths."""
        paths = []
        try:
            frequency = self.get_circulation_frequency(limit=10)
            if frequency:
                path = chart_generator.generate_bar_chart(
                    [str(r["BookName"])[:25] for r in frequency],
                    [int(r["Times"]) for r in frequency],
                    "Top circulated books",
                    "circulation_bar",
                )
                if path:
                    paths.append(path)

            categories = self.get_category_distribution()
            if categories:
                path = chart_generator.generate_pie_chart(
                    [r["Category"] for r in categories],
                    [int(r["c"]) for r in categories],
                    "Book distribution by category",
                    "category_pie",
                )
                if path:
                    paths.append(path)

            overview = self.get_overview()
            path = chart_generator.generate_pie_chart(
                ["On loan", "Available"],
                [overview["active_loans"], overview["available_copies"]],
                "Loan status of copies",
                "loan_status_pie",
            )
            if path:
                paths.append(path)
        except DatabaseError as exc:
            log_error("generate_charts", str(exc))
        return paths


stats_service = StatsService()
