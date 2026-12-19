"""System statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


class StatsService:
    """Aggregates library statistics from the database."""

    def _scalar(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["cnt"] or 0) if rows else 0

    def get_summary(self):
        """Return totals for books, users, loans and reservations; None on database failure."""
        try:
            return {
                "total_books": self._scalar("SELECT COUNT(*) AS cnt FROM book"),
                "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS cnt FROM book"),
                "total_users": self._scalar("SELECT COUNT(*) AS cnt FROM user"),
                "active_loans": self._scalar("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1"),
                "active_reservations": self._scalar(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
                ),
                "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) AS cnt FROM book"),
            }
        except DatabaseError as exc:
            log_error("stats_summary", str(exc))
            return None

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books with stock below the threshold: list of dicts with title and stock."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError as exc:
            log_error("low_stock_books", str(exc))
            return []
        return [{"book_id": r["BookId"], "title": r["BookName"], "stock": r["NumStorage"]} for r in rows]

    def circulation_frequency(self):
        """Books sorted by circulation frequency (descending)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId AS book_id, b.BookName AS title, COUNT(ur.RecordId) AS times FROM book b "
                "LEFT JOIN user_book ur ON ur.BookId = b.BookId AND (ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL) "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
            )
        except DatabaseError as exc:
            log_error("circulation_frequency", str(exc))
            return []
        return [dict(row) for row in rows]

    def category_distribution(self):
        try:
            rows = db_manager.execute_query(
                "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS category, COUNT(*) AS cnt "
                "FROM book GROUP BY 1 ORDER BY cnt DESC"
            )
        except DatabaseError as exc:
            log_error("category_distribution", str(exc))
            return []
        return [dict(row) for row in rows]

    def generate_charts(self):
        """Generate bar and pie charts from database results. Returns the list of saved PNG paths."""
        paths = []
        try:
            frequency = [row for row in self.circulation_frequency() if row["times"] > 0][:10]
            if frequency:
                path = chart_generator.bar_chart(
                    [(row["title"] or "")[:18] for row in frequency],
                    [row["times"] for row in frequency],
                    "Top circulated books",
                    prefix="circulation_bar",
                )
                if path:
                    paths.append(path)

            categories = self.category_distribution()
            if categories:
                path = chart_generator.pie_chart(
                    [row["category"] for row in categories],
                    [row["cnt"] for row in categories],
                    "Books by category",
                    prefix="category_pie",
                )
                if path:
                    paths.append(path)

            summary = self.get_summary()
            if summary:
                path = chart_generator.pie_chart(
                    ["Available copies", "On loan", "Reservations"],
                    [summary["available_copies"], summary["active_loans"], summary["active_reservations"]],
                    "Circulation status",
                    prefix="status_pie",
                )
                if path:
                    paths.append(path)
        except DatabaseError as exc:
            log_error("generate_charts", str(exc))
        return paths


stats_service = StatsService()
