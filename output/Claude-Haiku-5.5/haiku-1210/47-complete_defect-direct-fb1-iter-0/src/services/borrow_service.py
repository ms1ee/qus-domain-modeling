"""Circulation: borrowing, returning, reservation queues, circulation queries and statistics."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator


def today_str():
    return date.today().isoformat()


def due_date_for(borrow_time):
    """Return the due date (YYYY-MM-DD) for a borrow date string."""
    try:
        start = datetime.strptime(str(borrow_time), "%Y-%m-%d").date()
    except ValueError:
        return ""
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time):
    """True when today is after the due date of an active loan."""
    due = due_date_for(borrow_time)
    if not due:
        return False
    return date.today() > date.fromisoformat(due)


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _actor():
    return auth_service.current_student_id() or "system"


def _count(rows):
    return int(rows[0]["cnt"]) if rows else 0


class BorrowService:
    """Borrow, return and reserve books, and query circulation data.

    Inventory model: NumStorage = copies on the shelf, NumCanBorrow = copies available for loan
    (both decrease by 1 on borrow and increase by 1 on return), NumBookinged = reservation queue length.
    Total copies = NumStorage + copies currently on loan.
    """

    # ----- borrowing ----------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_tx(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("Student ID not found.")
                books = db_manager.query_tx(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not books:
                    raise TransactionAbort("Book ID not found.")
                book = books[0]
                if db_manager.query_tx(
                    conn,
                    "SELECT 1 AS x FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                ):
                    raise TransactionAbort("You have already borrowed this book and have not returned it yet.")
                active = _count(db_manager.query_tx(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,)))
                if active >= MAX_BORROW_LIMIT:
                    raise TransactionAbort(
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. "
                        "Please return a book first.")
                available = int(book["NumCanBorrow"])
                reserved = int(book["NumBookinged"])
                title = book["BookName"]
                reservation = db_manager.query_tx(
                    conn,
                    "SELECT rowid AS rid, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (student_id, book_id),
                )
                if reservation:
                    position = int(reservation[0]["BookingState"])
                    if position > available:
                        raise TransactionAbort(
                            f"No copy is free for you yet. You are #{position} in the queue and only "
                            f"{available} copy/copies are available for earlier queue members.")
                    db_manager.update_tx(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE rowid = ?",
                        (today, reservation[0]["rid"]),
                    )
                    db_manager.update_tx(
                        conn,
                        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND BookingState > ?",
                        (book_id, position),
                    )
                    db_manager.update_tx(
                        conn,
                        "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                        "NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (book_id,),
                    )
                else:
                    if available <= 0:
                        raise TransactionAbort(
                            "Sorry, this book is out of stock. You can reserve it to join the waiting queue.")
                    if available <= reserved:
                        raise TransactionAbort(
                            "All available copies are held for users in the waiting queue. "
                            "You can reserve this book to join the queue.")
                    db_manager.update_tx(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today),
                    )
                    db_manager.update_tx(
                        conn,
                        "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (book_id,),
                    )
                remaining = available - 1
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("BORROW", student_id, f"Borrowed book {book_id}")
        return True, (f"Borrow successful! '{title}' (ID: {book_id}) is due on {due_date_for(today)}. "
                      f"Remaining available copies: {remaining}.")

    # ----- returning ----------------------------------------------------------
    def return_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        today = today_str()
        notice = ""
        overdue_note = ""
        title = book_id
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.query_tx(
                    conn,
                    "SELECT rowid AS rid, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 LIMIT 1",
                    (student_id, book_id),
                )
                if not loans:
                    raise TransactionAbort("No active loan was found for this student and book.")
                loan = loans[0]
                db_manager.update_tx(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE rowid = ?",
                    (today, loan["rid"]),
                )
                db_manager.update_tx(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                book_rows = db_manager.query_tx(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if book_rows:
                    title = book_rows[0]["BookName"]
                try:
                    borrow_date = datetime.strptime(str(loan["BorrowTime"]), "%Y-%m-%d").date()
                    days_late = (date.today() - (borrow_date + timedelta(days=LOAN_PERIOD_DAYS))).days
                    if days_late > 0:
                        overdue_note = f" Note: the book was returned {days_late} day(s) overdue."
                except ValueError:
                    pass
                next_rows = db_manager.query_tx(
                    conn,
                    "SELECT ur.StudentId, u.Name FROM user_book ur JOIN user u ON u.StudentId = ur.StudentId "
                    "WHERE ur.BookId = ? AND ur.BookingState > 0 ORDER BY ur.BookingState LIMIT 1",
                    (book_id,),
                )
                if next_rows:
                    notice = (f"\nNotice: {next_rows[0]['Name']} ({next_rows[0]['StudentId']}) is first in the "
                              f"queue and can now borrow this book.")
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("RETURN", student_id, f"Returned book {book_id}")
        return True, f"Return successful! '{title}' (ID: {book_id}) has been returned.{overdue_note}{notice}"

    # ----- reservations -------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_tx(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    raise TransactionAbort("Student ID not found.")
                books = db_manager.query_tx(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not books:
                    raise TransactionAbort("Book ID not found.")
                book = books[0]
                if db_manager.query_tx(
                    conn,
                    "SELECT 1 AS x FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                ):
                    raise TransactionAbort("You are currently borrowing this book.")
                existing = db_manager.query_tx(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (student_id, book_id),
                )
                if existing:
                    raise TransactionAbort(
                        f"You are already in the queue for this book (queue number {existing[0]['BookingState']}).")
                if int(book["NumCanBorrow"]) > 0:
                    raise TransactionAbort("Copies are currently available. Please borrow the book directly.")
                on_loan = _count(db_manager.query_tx(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (book_id,)))
                total_copies = int(book["NumStorage"]) + on_loan
                if int(book["NumBookinged"]) >= total_copies:
                    raise TransactionAbort("The reservation queue for this book is full.")
                position = _count(db_manager.query_tx(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (book_id,))) + 1
                db_manager.update_tx(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, today, position),
                )
                db_manager.update_tx(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                title = book["BookName"]
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("RESERVE", student_id, f"Reserved book {book_id} at queue {position}")
        return True, (f"Reservation successful! You are #{position} in the queue for '{title}'. "
                      f"Your queue number: {position}.")

    def cancel_reservation(self, student_id, book_id):
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_tx(
                    conn,
                    "SELECT rowid AS rid, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BookingState > 0 LIMIT 1",
                    (student_id, book_id),
                )
                if not rows:
                    raise TransactionAbort("No active reservation was found for this book.")
                position = int(rows[0]["BookingState"])
                db_manager.update_tx(conn, "DELETE FROM user_book WHERE rowid = ?", (rows[0]["rid"],))
                db_manager.update_tx(
                    conn,
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?",
                    (book_id, position),
                )
                db_manager.update_tx(
                    conn,
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("RESERVE_CANCEL", student_id, f"Cancelled reservation for book {book_id}")
        return True, "Your reservation has been cancelled."

    # ----- queries ------------------------------------------------------------
    def get_user_circulation(self, student_id):
        """Return dict with 'borrowed', 'history' and 'reservations' lists for a user."""
        student_id = _clean(student_id) or ""
        base = ("SELECT u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
                "FROM user_book u JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ?")
        borrowed = db_manager.execute_query(base + " AND u.BorrowState = 1 ORDER BY u.BorrowTime", (student_id,))
        history = db_manager.execute_query(
            base + " AND u.BorrowState = 0 AND u.BookingState = 0 AND u.ReturnTime IS NOT NULL "
                   "ORDER BY u.ReturnTime DESC", (student_id,))
        reservations = db_manager.execute_query(
            base + " AND u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookingState", (student_id,))
        for record in borrowed:
            record["due_date"] = due_date_for(record["BorrowTime"])
            record["overdue"] = is_overdue(record["BorrowTime"])
        return {"borrowed": borrowed, "history": history, "reservations": reservations}

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT u.StudentId, s.Name, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN user s ON s.StudentId = u.StudentId JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime"
        )
        for record in rows:
            record["due_date"] = due_date_for(record["BorrowTime"])
            record["overdue"] = is_overdue(record["BorrowTime"])
        return rows

    def get_reservation_queues(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, u.StudentId, s.Name, u.BookingState FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId JOIN user s ON s.StudentId = u.StudentId "
            "WHERE u.BookingState > 0 ORDER BY b.BookId, u.BookingState"
        )

    def get_circulation_frequency(self):
        """Books sorted by how many times they have been circulated (loans, including returns)."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.rowid) AS times FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )

    def get_statistics(self):
        return {
            "total_books": _count(db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")),
            "total_users": _count(db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")),
            "current_loans": _count(db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")),
            "current_reservations": _count(db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")),
            "low_stock": db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,)),
            "frequency": self.get_circulation_frequency(),
        }


borrow_service = BorrowService()
