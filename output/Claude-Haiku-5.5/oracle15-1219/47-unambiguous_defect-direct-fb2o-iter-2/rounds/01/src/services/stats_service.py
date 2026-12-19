"""System statistics and chart data."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    def _scalar(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return 0
        if not rows:
            return 0
        return int(list(rows[0].values())[0] or 0)

    def get_overview(self):
        return {
            "total_books": self._scalar("SELECT COUNT(*) AS c FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) AS c FROM user"),
            "active_loans": self._scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1"),
            "reservations": self._scalar(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
            "total_stock": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) AS c FROM book"),
            "low_stock": len(self.get_low_stock_books()),
        }

    def get_low_stock_books(self):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            )
        except DatabaseError:
            return []

    def get_circulation_frequency(self):
        try:
            return db_manager.execute_query(
                "SELECT b.BookId, b.BookName, "
                "COALESCE(SUM(CASE WHEN ur.BorrowState = 1 OR ur.ReturnTime IS NOT NULL THEN 1 ELSE 0 END), 0) AS Times "
                "FROM book b LEFT JOIN user_book ur ON ur.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DatabaseError:
            return []

    def get_category_distribution(self):
        try:
            return db_manager.execute_query(
                "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
                "COUNT(*) AS Total FROM book GROUP BY 1 ORDER BY Total DESC"
            )
        except DatabaseError:
            return []

    def generate_charts(self):
        """Generate PNG charts into data/charts. Returns a list of saved file paths."""
        paths = []
        frequency = self.get_circulation_frequency()[:10]
        if frequency:
            path = chart_generator.generate_bar_chart(
                [str(r["BookName"])[:15] for r in frequency],
                [int(r["Times"]) for r in frequency],
                "Top circulated books",
                "circulation_frequency",
            )
            if path:
                paths.append(path)
        categories = self.get_category_distribution()
        if categories:
            path = chart_generator.generate_pie_chart(
                [r["Category"] for r in categories],
                [int(r["Total"]) for r in categories],
                "Book distribution by category",
                "category_distribution",
            )
            if path:
                paths.append(path)
        overview = self.get_overview()
        status_values = [
            overview["total_stock"],
            overview["active_loans"],
            overview["reservations"],
        ]
        path = chart_generator.generate_pie_chart(
            ["In stock", "On loan", "Reserved"],
            status_values,
            "Circulation status",
            "circulation_status",
        )
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
