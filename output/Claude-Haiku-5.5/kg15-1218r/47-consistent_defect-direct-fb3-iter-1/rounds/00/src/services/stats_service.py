"""System statistics and chart generation based on database query results."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import DatabaseError, db_manager


class StatsService:
    """Read-only statistics for administrators."""

    @staticmethod
    def _rows(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_totals(self):
        """Return total book copies, distinct books and users."""
        books = self._rows("SELECT COUNT(*) AS n, COALESCE(SUM(NumStorage), 0) AS copies FROM book")
        users = self._rows("SELECT COUNT(*) AS n FROM user")
        if not books or not users:
            return None
        return {"books": books[0]["n"], "copies": books[0]["copies"], "users": users[0]["n"]}

    def get_loan_and_reservation_counts(self):
        rows = self._rows(
            "SELECT SUM(CASE WHEN BorrowState = 1 THEN 1 ELSE 0 END) AS loans, "
            "SUM(CASE WHEN BookingState > 0 THEN 1 ELSE 0 END) AS reservations FROM user_book"
        )
        if not rows:
            return {"loans": 0, "reservations": 0}
        return {"loans": int(rows[0]["loans"] or 0), "reservations": int(rows[0]["reservations"] or 0)}

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose available quantity is below the threshold."""
        return self._rows(
            "SELECT BookId, BookName, NumCanBorrow AS CurrentStock, NumStorage AS TotalCopies FROM book "
            "WHERE NumCanBorrow < ? ORDER BY CurrentStock, BookName",
            (threshold,),
        )

    def get_circulation_frequency(self):
        """Books with their circulation counts, sorted by frequency (highest first)."""
        return self._rows(
            "SELECT b.BookId, b.BookName, COUNT(ub.RecordId) AS Times FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )

    def generate_charts(self):
        """Create statistical charts from query results. Returns a list of PNG paths."""
        paths = []

        frequency = [row for row in self.get_circulation_frequency() if int(row["Times"]) > 0][:10]
        if frequency:
            path = chart_generator.bar_chart(
                [row["BookName"] for row in frequency],
                [int(row["Times"]) for row in frequency],
                "Top 10 most circulated books",
                "circulation_bar",
                "Book",
                "Circulation count",
            )
            if path:
                paths.append(path)

        categories = self._rows(
            "SELECT COALESCE(NULLIF(TRIM(Category), ''), 'Uncategorized') AS Category, "
            "COALESCE(SUM(NumStorage), 0) AS Copies FROM book GROUP BY Category ORDER BY Copies DESC"
        )
        if categories:
            path = chart_generator.pie_chart(
                [row["Category"] for row in categories],
                [int(row["Copies"]) for row in categories],
                "Book copies by category",
                "category_pie",
            )
            if path:
                paths.append(path)

        records = self._rows("SELECT BorrowState, BookingState, ReturnTime FROM user_book")
        loans = sum(1 for r in records if int(r["BorrowState"] or 0) == 1)
        reserved = sum(1 for r in records if int(r["BookingState"] or 0) > 0)
        returned = sum(
            1 for r in records
            if int(r["BorrowState"] or 0) == 0 and int(r["BookingState"] or 0) == 0 and r["ReturnTime"]
        )
        path = chart_generator.pie_chart(
            ["On loan", "Reserved", "Returned"], [loans, reserved, returned], "Circulation status", "status_pie"
        )
        if path:
            paths.append(path)
        return paths


stats_service = StatsService()
