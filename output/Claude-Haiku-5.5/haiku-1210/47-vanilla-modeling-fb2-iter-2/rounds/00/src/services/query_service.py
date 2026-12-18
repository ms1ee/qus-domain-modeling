"""Statistics, book status and chart generation."""
from config import settings
from services.book_service import book_service
from utils.chart_generator import chart_generator
from utils.database import db_manager, DatabaseError
from utils.logger import log_error


class QueryService:
    def get_system_statistics(self):
        stats = {
            "total_books": 0,
            "total_users": 0,
            "active_loans": 0,
            "active_reservations": 0,
            "low_stock": [],
            "circulation": [],
        }
        try:
            stats["total_books"] = int(db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])
            stats["total_users"] = int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
            stats["active_loans"] = int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"])
            stats["active_reservations"] = int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0 AND BorrowState = 0")[0]["c"])
            low = db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (settings.LOW_STOCK_THRESHOLD,),
            )
            stats["low_stock"] = [{"book_id": r["BookId"], "book_name": r["BookName"],
                                   "stock": r["NumStorage"]} for r in low]
            circ = db_manager.execute_query(
                "SELECT b.BookId, b.BookName, COALESCE(SUM(CASE WHEN ub.BorrowState = 1 "
                "OR ub.ReturnTime IS NOT NULL THEN 1 ELSE 0 END), 0) AS times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId "
                "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
            )
            stats["circulation"] = [{"book_id": r["BookId"], "book_name": r["BookName"],
                                     "times": int(r["times"])} for r in circ]
        except DatabaseError:
            pass
        return stats

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.BorrowState, ub.BookingState "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND (ub.BorrowState = 1 OR ub.BookingState > 0) "
                "ORDER BY ub.BorrowState DESC, ub.BookingState ASC, ub.BorrowTime ASC",
                (book.bookId,),
            )
        except DatabaseError:
            rows = []
        records = []
        for r in rows:
            if r["BorrowState"]:
                state = "On loan"
            else:
                state = f"Reserved (queue #{r['BookingState']})"
            records.append({"student_id": r["StudentId"], "name": r["Name"],
                            "state": state, "date": r["BorrowTime"]})
        return {
            "book": book,
            "on_loan_count": book.numStorage - book.numCanBorrow,
            "records": records,
        }

    def generate_charts(self):
        """Create a bar chart (circulation frequency) and a pie chart (copy status). Returns paths."""
        paths = []
        try:
            stats = self.get_system_statistics()
            top = stats["circulation"][:10]
            if top and any(item["times"] for item in top):
                paths.append(chart_generator.bar_chart(
                    [item["book_name"][:18] for item in top],
                    [item["times"] for item in top],
                    "Circulation frequency (top 10)", "circulation_bar", "Book", "Times circulated"))
            totals = db_manager.execute_query(
                "SELECT COALESCE(SUM(NumStorage), 0) AS total, COALESCE(SUM(NumCanBorrow), 0) AS avail "
                "FROM book")[0]
            total, avail = int(totals["total"]), int(totals["avail"])
            paths.append(chart_generator.pie_chart(
                ["Available", "On loan"], [avail, total - avail],
                "Copy status across all books", "loan_status_pie"))
        except DatabaseError as exc:
            log_error("generate_charts", str(exc))
        return [p for p in paths if p]


query_service = QueryService()
