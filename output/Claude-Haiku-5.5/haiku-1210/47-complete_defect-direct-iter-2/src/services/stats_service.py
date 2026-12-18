"""System statistics and chart data service."""
from config.settings import LOW_STOCK_THRESHOLD
from services.common import ACTIVE_LOAN_SQL, ACTIVE_RESERVATION_SQL
from utils.chart_generator import chart_generator
from utils.database import db_manager
from utils.logger import log_operation


def _short(text, limit=22):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[:limit - 3] + "..."


class StatsService:
    """Aggregated statistics for administrators."""

    @staticmethod
    def _scalar(sql, params=()):
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        return int(rows[0]["c"] or 0)

    def get_totals(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "total_stock": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "current_loans": self._scalar(f"SELECT COUNT(*) AS c FROM user_book WHERE {ACTIVE_LOAN_SQL}"),
            "current_reservations": self._scalar(
                f"SELECT COUNT(*) AS c FROM user_book WHERE {ACTIVE_RESERVATION_SQL}"
            ),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose on-shelf stock is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage ASC, BookName ASC",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books sorted by number of loans (current and returned), most circulated first."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName ASC"
        )

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS category, COUNT(*) AS count "
            "FROM book GROUP BY category ORDER BY count DESC, category ASC"
        )

    def generate_charts(self):
        """Create bar and pie charts from database results. Returns a list of PNG paths."""
        chart_generator.clean_old_charts()
        paths = []
        frequency = [row for row in self.get_circulation_frequency()[:10] if row["times"] > 0]
        if frequency:
            path = chart_generator.bar_chart(
                labels=[_short(row["BookName"]) for row in frequency],
                values=[int(row["times"]) for row in frequency],
                title="Top circulated books",
                xlabel="Book",
                ylabel="Circulation count",
                name="circulation_frequency",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.pie_chart(
                labels=[row["category"] for row in categories],
                values=[int(row["count"]) for row in categories],
                title="Book distribution by category",
                name="category_distribution",
            )
            if path:
                paths.append(path)
        log_operation("generate charts", "admin", f"charts={len(paths)}")
        return paths


stats_service = StatsService()
