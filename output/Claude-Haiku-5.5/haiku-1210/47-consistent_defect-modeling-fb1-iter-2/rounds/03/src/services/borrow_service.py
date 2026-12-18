"""Circulation service: borrowing, returning and reserving books."""
import datetime
import sqlite3

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_SAME_BOOK_BORROW,
)
from utils.database import db_manager, query_in
from utils.logger import log_error, log_operation
from utils.validators import validator


def _today():
    return datetime.date.today().isoformat()


class BorrowService:
    @staticmethod
    def get_borrow_limit(user):
        return MAX_BORROW_ADMIN if int(user.get("IsAdmin") or 0) == 1 else MAX_BORROW_REGULAR

    @staticmethod
    def calculate_due_date(borrow_date):
        start = datetime.date.fromisoformat(str(borrow_date))
        return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()

    @staticmethod
    def _count(conn, sql, params=()):
        return int(query_in(conn, sql, params)[0]["c"])

    @staticmethod
    def _normalize_ids(student_id, book_id):
        student_id = "" if student_id is None else str(student_id).strip()
        book_id = "" if book_id is None else str(book_id).strip()
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return None, None, err
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            return None, None, err
        return student_id, book_id, ""

    @staticmethod
    def _process_reservation_queue(conn, book_id):
        """Promote the first reservation after a return. Returns a notice string."""
        heads = query_in(
            conn,
            "SELECT * FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState, LoanId LIMIT 1",
            (book_id,),
        )
        if not heads:
            return ""
        head = heads[0]
        conn.execute(
            "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
            (head["LoanId"],),
        )
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BookingState > 0",
            (book_id,),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 "
            "ELSE 0 END, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        return f"Reservation notice: user {head['StudentId']} (first in queue) has been notified."

    # ----- borrow ----------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        student_id, book_id, err = self._normalize_ids(student_id, book_id)
        if student_id is None:
            return False, err

        try:
            with db_manager.transaction() as conn:
                users = query_in(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
                if not users:
                    return False, "Student ID not found. Please register before borrowing."
                books = query_in(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not books:
                    return False, f"Book ID {book_id} does not exist."
                user, book = users[0], books[0]
                title = book["BookName"]

                if int(book["NumCanBorrow"]) <= 0:
                    return False, (f"Insufficient stock: no copies of '{title}' are available. "
                                   f"You may reserve it instead.")

                same_copies = self._count(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1",
                    (student_id, book_id),
                )
                if same_copies >= MAX_SAME_BOOK_BORROW:
                    return False, (f"This book has already been borrowed by the current user "
                                   f"({same_copies} copies, maximum {MAX_SAME_BOOK_BORROW}).")

                limit = self.get_borrow_limit(user)
                total = self._count(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                )
                if total >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books."

                borrow_date = _today()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, borrow_date),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, "
                    "NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a database error. Please try again."

        due = self.calculate_due_date(borrow_date)
        log_operation("borrow_book", student_id, f"Borrowed book {book_id}; due {due}")
        return True, (f"Borrow successful! '{title}' (ID: {book_id}) borrowed on {borrow_date}. "
                      f"Due date: {due}.")

    # ----- return ----------------------------------------------------------
    def return_book(self, student_id, book_id):
        student_id, book_id, err = self._normalize_ids(student_id, book_id)
        if student_id is None:
            return False, err

        try:
            with db_manager.transaction() as conn:
                loans = query_in(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY LoanId LIMIT 1",
                    (student_id, book_id),
                )
                if not loans:
                    return False, "No active loan of this book was found for the given student ID."
                loan = loans[0]
                books = query_in(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not books:
                    return False, "Book record not found."
                book = books[0]

                return_date = _today()
                if return_date < loan["BorrowTime"]:
                    return False, "Return date cannot be earlier than the borrow date."

                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
                    (return_date, loan["LoanId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                notice = self._process_reservation_queue(conn, book_id)
                title = book["BookName"]
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again."

        log_operation("return_book", student_id, f"Returned book {book_id}")
        message = f"Return successful! '{title}' (ID: {book_id}) returned on {return_date}."
        if notice:
            message += " " + notice
        return True, message

    # ----- reserve ---------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        student_id, book_id, err = self._normalize_ids(student_id, book_id)
        if student_id is None:
            return False, err

        try:
            with db_manager.transaction() as conn:
                users = query_in(conn, "SELECT 1 FROM user WHERE StudentId = ?", (student_id,))
                if not users:
                    return False, "Student ID not found. Please register first."
                books = query_in(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not books:
                    return False, f"Book ID {book_id} does not exist."
                book = books[0]
                title = book["BookName"]

                if int(book["NumCanBorrow"]) > 0:
                    return False, (f"'{title}' has copies available. "
                                   f"Please borrow it directly instead of reserving.")

                existing = query_in(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0",
                    (student_id, book_id),
                )
                if existing:
                    return False, (f"You are already in the reservation queue "
                                   f"(queue number {existing[0]['BookingState']}).")

                on_loan = self._count(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (book_id,),
                )
                total_copies = int(book["NumStorage"]) + on_loan
                if int(book["NumBookinged"]) >= total_copies:
                    return False, "The reservation queue for this book is full."

                position = int(book["NumBookinged"]) + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, _today(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again."

        log_operation("reserve_book", student_id, f"Reserved book {book_id}; queue {position}")
        return True, (f"Reservation successful for '{title}' (ID: {book_id}). "
                      f"Your queue number is {position}.")

    # ----- queries ---------------------------------------------------------
    @staticmethod
    def _annotate(row):
        today = datetime.date.today()
        if int(row.get("BorrowState") or 0) == 1 and row.get("BorrowTime"):
            due = datetime.date.fromisoformat(BorrowService.calculate_due_date(row["BorrowTime"]))
            row["DueDate"] = due.isoformat()
            row["Overdue"] = today > due
        return row

    def get_user_circulation(self, student_id):
        """Return {'borrowing': [...], 'returned': [...], 'reservations': [...]}."""
        rows = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.LoanId DESC",
            (str(student_id).strip(),),
        )
        result = {"borrowing": [], "returned": [], "reservations": []}
        for row in rows:
            if int(row.get("BookingState") or 0) > 0:
                row["QueueNumber"] = row["BookingState"]
                result["reservations"].append(row)
            elif int(row.get("BorrowState") or 0) == 1:
                result["borrowing"].append(self._annotate(row))
            elif row.get("ReturnTime"):
                result["returned"].append(row)
        return result

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId"
        )
        return [self._annotate(row) for row in rows]

    def get_active_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BookingState AS QueueNumber "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
