"""System statistics and chart data preparation."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.chart_generator import chart_generator
from utils.database import db_manager


class StatisticsService:
    def get_summary(self):
        books = db_manager.execute_query(
            "SELECT COUNT(*) AS books, COALESCE(SUM(NumStorage), 0) AS copies, "
            "COALESCE(SUM(NumCanBorrow), 0) AS available FROM book")[0]
        users = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
        loans = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")[0]["cnt"]
        reservations = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")[0]["cnt"]
        return {
            "total_books": books["books"],
            "total_copies": books["copies"],
            "available_copies": books["available"],
            "total_users": users,
            "active_loans": loans,
            "reservations": reservations,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName", (threshold,))

    def get_circulation_frequency(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName")

    def get_category_distribution(self):
        return db_manager.execute_query(
            "SELECT COALESCE(NULLIF(Category, ''), 'Uncategorized') AS Category, "
            "SUM(NumStorage) AS Copies FROM book GROUP BY 1 ORDER BY Copies DESC")

    def generate_charts(self):
        """Generate PNG charts into data/charts. Returns the list of saved file paths."""
        paths = []
        frequent = [row for row in self.get_circulation_frequency() if row["Frequency"] > 0][:10]
        if frequent:
            path = chart_generator.generate_bar_chart(
                [(row["BookName"], row["Frequency"]) for row in frequent],
                "Top 10 most circulated books", "circulation_frequency", "Book", "Times circulated")
            if path:
                paths.append(path)
        categories = [(row["Category"], row["Copies"]) for row in self.get_category_distribution()]
        path = chart_generator.generate_pie_chart(categories, "Collection by category", "category_distribution")
        if path:
            paths.append(path)
        summary = self.get_summary()
        on_loan = int(summary["total_copies"]) - int(summary["available_copies"])
        path = chart_generator.generate_pie_chart(
            [("Available", int(summary["available_copies"])), ("On loan", on_loan)],
            "Copies available vs on loan", "loan_status")
        if path:
            paths.append(path)
        return paths


statistics_service = StatisticsService()
