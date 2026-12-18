"""Read-only queries: personal history, book status and system statistics."""
import datetime

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager

_LOAN_QUERY = """
SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime,
       ub.BorrowState, ub.BookingState
FROM user_book ub
JOIN user u ON u.StudentId = ub.StudentId
JOIN book b ON b.BookId = ub.BookId
"""


def _due_date(borrow_time):
    try:
        start = datetime.date.fromisoformat(str(borrow_time)[:10])
    except ValueError:
        return None
    return start + datetime.timedelta(days=LOAN_PERIOD_DAYS)


def _annotate(row):
    due = _due_date(row.get("BorrowTime"))
    row["DueDate"] = due.isoformat() if due else "-"
    return row


class QueryService:
    """Provides read-only views of circulation and inventory data."""

    def user_circulation(self, student_id) -> dict:
        rows = db_manager.execute_query(
            _LOAN_QUERY + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (student_id,))
        today = datetime.date.today()
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            _annotate(row)
            if int(row["BorrowState"] or 0) == 1:
                due = _due_date(row["BorrowTime"])
                row["Status"] = "OVERDUE" if due and today > due else "BORROWED"
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                row["Status"] = f"RESERVED (queue #{row['BookingState']})"
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                row["Status"] = "RETURNED"
                result["returned"].append(row)
        return result

    def book_status(self, book_id):
        books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        if not books:
            return None
        loans = [_annotate(r) for r in db_manager.execute_query(
            _LOAN_QUERY + " WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (book_id,))]
        reservations = db_manager.execute_query(
            _LOAN_QUERY + " WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (book_id,))
        returned = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND ReturnTime IS NOT NULL", (book_id,))
        return {
            "book": books[0],
            "loans": loans,
            "reservations": reservations,
            "returned_count": int(returned[0]["cnt"]) if returned else 0,
        }

    def all_active_loans(self) -> list:
        rows = db_manager.execute_query(
            _LOAN_QUERY + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [_annotate(r) for r in rows]

    def overdue_loans(self) -> list:
        today = datetime.date.today()
        overdue = []
        for row in self.all_active_loans():
            due = _due_date(row["BorrowTime"])
            if due and today > due:
                row["Status"] = "OVERDUE"
                overdue.append(row)
        return overdue

    def _scalar(self, sql, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        if not rows:
            return 0
        value = list(rows[0].values())[0]
        return int(value or 0)

    def system_stats(self) -> dict:
        stats = {
            "total_books": self._scalar("SELECT COUNT(*) FROM book"),
            "total_users": self._scalar("SELECT COUNT(*) FROM user"),
            "total_copies": self._scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "available_copies": self._scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
            "active_loans": self._scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "active_reservations": self._scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"),
        }
        stats["overdue_count"] = len(self.overdue_loans())
        stats["low_stock"] = db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookId",
            (LOW_STOCK_THRESHOLD,))
        stats["circulation_frequency"] = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, COUNT(*) AS times FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL "
            "GROUP BY ub.BookId, b.BookName ORDER BY times DESC, b.BookName")
        stats["category_distribution"] = db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS count "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY count DESC")
        return stats


query_service = QueryService()
