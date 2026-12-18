"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR, MAX_SAME_BOOK_BORROW
from models.book import Book
from models.user import User
from services.common import clean, current_actor, guarded
from utils.database import db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import validator


def remove_reservation_in_tx(conn, student_id, book_id, queue_no):
    """Delete a reservation row inside an open transaction and renumber the queue."""
    conn.execute(
        "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState = ? AND BorrowState = 0",
        (student_id, book_id, queue_no),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, queue_no),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )


def _with_due_date(row):
    try:
        borrowed = date.fromisoformat(str(row["BorrowTime"])[:10])
    except ValueError:
        borrowed = date.today()
    due = borrowed + timedelta(days=LOAN_PERIOD_DAYS)
    row["due_date"] = due.isoformat()
    row["overdue"] = date.today() > due
    return row


class BorrowService:
    @staticmethod
    def borrow_limit(is_admin):
        return MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR

    @guarded("result")
    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Login is not required; the student ID identifies the borrower."""
        sid, bid = clean(student_id), clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        today = date.today()

        def work(conn):
            user_row = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
            if user_row is None:
                return False, "Student ID not found. Please register first."
            user = User.from_row(user_row)
            book_row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if book_row is None:
                return False, f"Book ID {bid} does not exist."
            book = Book.from_row(book_row)
            if book.num_can_borrow <= 0:
                return False, f"'{book.book_name}' is out of stock (0 copies available). You may reserve it instead."
            same = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                                   "AND BorrowState = 1", (sid, bid))["c"]
            if same >= MAX_SAME_BOOK_BORROW:
                return False, (f"You have already borrowed '{book.book_name}' {same} time(s). "
                               f"A user may hold at most {MAX_SAME_BOOK_BORROW} copies of the same book.")
            active = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                               (sid,))["c"]
            limit = self.borrow_limit(user.is_administrator)
            if active >= limit:
                return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today.isoformat()),
            )
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0",
                (bid,),
            )
            due = today + timedelta(days=LOAN_PERIOD_DAYS)
            return True, (f"Borrow successful: '{book.book_name}' (ID: {bid}). Borrow date: "
                          f"{today.isoformat()}, due date: {due.isoformat()}. "
                          f"Copies still available: {book.num_can_borrow - 1}.")

        ok, msg = db_manager.run_in_transaction(work)
        if ok:
            log_operation("book borrow", sid, f"borrowed book {bid}")
        return ok, msg

    @guarded("result")
    def return_book(self, student_id, book_id):
        sid, bid = clean(student_id), clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        today = date.today().isoformat()

        def work(conn):
            loan = fetch_one(conn, "SELECT Id FROM user_book WHERE StudentId = ? AND BookId = ? "
                                   "AND BorrowState = 1 ORDER BY Id LIMIT 1", (sid, bid))
            if loan is None:
                return False, "You have no active loan for this book."
            book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE Id = ?",
                (today, loan["Id"]),
            )
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            name = book["BookName"] if book else bid
            message = f"Return successful: '{name}' returned on {today}."
            head = fetch_one(conn, "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                                   "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
            if head is not None:
                remove_reservation_in_tx(conn, head["StudentId"], bid, head["BookingState"])
                message += (f" Reservation queue: the next reader (student {head['StudentId']}) "
                            "has been notified that the book is available.")
            return True, message

        ok, msg = db_manager.run_in_transaction(work)
        if ok:
            log_operation("book return", sid, f"returned book {bid}")
        return ok, msg

    @guarded("result")
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is currently out of stock."""
        sid, bid = clean(student_id), clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        today = date.today().isoformat()

        def work(conn):
            if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                return False, "Student ID not found. Please register first."
            row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if row is None:
                return False, f"Book ID {bid} does not exist."
            book = Book.from_row(row)
            if book.num_can_borrow > 0:
                return False, (f"'{book.book_name}' still has {book.num_can_borrow} copy(ies) available. "
                               "Please borrow it directly.")
            on_loan = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                (bid,))["c"]
            total_copies = book.num_storage + on_loan
            if total_copies <= 0:
                return False, f"'{book.book_name}' has no copies, so reservations are not accepted."
            if fetch_one(conn, "SELECT Id FROM user_book WHERE StudentId = ? AND BookId = ? "
                               "AND BookingState > 0", (sid, bid)):
                return False, f"You already have a reservation for '{book.book_name}'."
            if book.num_booked >= total_copies:
                return False, f"The reservation queue for '{book.book_name}' is full."
            queue_no = fetch_one(conn, "SELECT COALESCE(MAX(BookingState), 0) + 1 AS c FROM user_book "
                                       "WHERE BookId = ? AND BookingState > 0", (bid,))["c"]
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, today, queue_no),
            )
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            return True, f"Reservation successful for '{book.book_name}'. Your queue number is {queue_no}."

        ok, msg = db_manager.run_in_transaction(work)
        if ok:
            log_operation("book reserve", sid, f"reserved book {bid}")
        return ok, msg

    @guarded("optional")
    def get_user_circulation(self, student_id):
        sid = clean(student_id)
        if not db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
            return None
        rows = db_manager.execute_query(
            "SELECT ub.Id, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.Id DESC",
            (sid,),
        )
        current, reservations, history = [], [], []
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                current.append(_with_due_date(row))
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(row)
            else:
                history.append(row)
        return {"current": current, "reservations": reservations, "history": history}

    @guarded("list")
    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.Id"
        )
        return [_with_due_date(row) for row in rows]

    @guarded("list")
    def get_all_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.BookId, ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
