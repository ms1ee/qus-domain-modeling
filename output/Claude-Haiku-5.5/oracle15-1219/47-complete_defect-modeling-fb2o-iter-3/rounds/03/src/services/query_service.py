"""Read-only queries: book search, book status, user history and statistics."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD
from utils.database import db_manager


def compute_due_date(borrow_time):
    """Return the due date (YYYY-MM-DD) for a loan starting at borrow_time."""
    try:
        base = datetime.strptime(str(borrow_time)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (base + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def loan_status(due_date):
    if not due_date:
        return "Unknown"
    return "Overdue" if date.today().isoformat() > due_date else "On loan"


def _decorate_loans(rows):
    for row in rows:
        row["DueDate"] = compute_due_date(row.get("BorrowTime"))
        row["Status"] = loan_status(row["DueDate"])
    return rows


def _escape_like(text):
    """Escape LIKE wildcards using '!' as the escape character."""
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


class QueryService:
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches."""
        conditions = []
        params = []
        if title:
            conditions.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{_escape_like(title.strip())}%")
        if author:
            conditions.append("Auth = ?")
            params.append(author.strip())
        if category:
            conditions.append("Category = ?")
            params.append(category.strip())
        if book_id:
            conditions.append("BookId = ?")
            params.append(book_id.strip())
        if publisher:
            conditions.append("Publisher = ?")
            params.append(publisher.strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def get_book_status(self, book_id):
        """Return book details with its active loans and reservation queue, or None."""
        bid = str(book_id or "").strip()
        books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not books:
            return None
        loans = db_manager.execute_query(
            "SELECT u.StudentId AS StudentId, u.BookId AS BookId, b.BookName AS BookName, u.BorrowTime AS BorrowTime "
            "FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BookId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT StudentId, BookId, BookingState AS QueuePosition FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        return {"book": books[0], "loans": _decorate_loans(loans), "reservations": reservations}

    def get_active_loans(self, student_id):
        return _decorate_loans(db_manager.execute_query(
            "SELECT u.StudentId AS StudentId, u.BookId AS BookId, b.BookName AS BookName, u.BorrowTime AS BorrowTime "
            "FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime",
            (str(student_id).strip(),),
        ))

    def get_all_active_loans(self):
        return _decorate_loans(db_manager.execute_query(
            "SELECT u.StudentId AS StudentId, u.BookId AS BookId, b.BookName AS BookName, u.BorrowTime AS BorrowTime "
            "FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime"
        ))

    def get_reservations(self, student_id=None):
        sql = (
            "SELECT u.StudentId AS StudentId, u.BookId AS BookId, b.BookName AS BookName, "
            "u.BookingState AS QueuePosition FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BorrowState = 0 AND u.BookingState > 0"
        )
        params = []
        if student_id:
            sql += " AND u.StudentId = ?"
            params.append(str(student_id).strip())
        sql += " ORDER BY u.BookId, u.BookingState"
        return db_manager.execute_query(sql, params)

    def get_user_history(self, student_id):
        """Return currently borrowed items, past returns and reservations for a user."""
        sid = str(student_id).strip()
        returned = db_manager.execute_query(
            "SELECT u.BookId AS BookId, b.BookName AS BookName, u.BorrowTime AS BorrowTime, u.ReturnTime AS ReturnTime "
            "FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState = 0 AND u.ReturnTime IS NOT NULL "
            "ORDER BY u.ReturnTime DESC",
            (sid,),
        )
        return {
            "borrowed": self.get_active_loans(sid),
            "returned": returned,
            "reserved": self.get_reservations(sid),
        }

    def get_statistics(self):
        """System-wide statistics for administrators."""
        frequency = db_manager.execute_query(
            "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(u.BookId) AS Times "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
        )
        low_stock = db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage AS Stock FROM book WHERE NumStorage < ? "
            "ORDER BY NumStorage, BookName",
            (LOW_STOCK_THRESHOLD,),
        )
        return {
            "total_books": db_manager.scalar("SELECT COUNT(*) FROM book", default=0),
            "total_users": db_manager.scalar("SELECT COUNT(*) FROM user", default=0),
            "active_loans": db_manager.scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1", default=0),
            "reservations": db_manager.scalar(
                "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0", default=0
            ),
            "low_stock": low_stock,
            "frequency": frequency,
        }


query_service = QueryService()
