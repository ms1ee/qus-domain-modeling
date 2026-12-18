"""Circulation management: borrow, return, reservation queue, records, and statistics."""
import sqlite3
from datetime import date, datetime, timedelta

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import db_manager
from utils.errors import BusinessError
from utils.logger import log_error, log_operation
from utils.validators import validator


def _norm(value):
    return "" if value is None else str(value).strip()


class BorrowService:
    # ---------- date helpers ----------
    @staticmethod
    def _today_str():
        return date.today().strftime(DATE_FORMAT)

    @staticmethod
    def due_date(borrow_time):
        try:
            start = datetime.strptime(str(borrow_time), DATE_FORMAT).date()
        except ValueError:
            return None
        return start + timedelta(days=LOAN_PERIOD_DAYS)

    def is_overdue(self, borrow_time, return_time=None):
        due = self.due_date(borrow_time)
        if due is None:
            return False
        if return_time:
            try:
                compared = datetime.strptime(str(return_time), DATE_FORMAT).date()
            except ValueError:
                compared = date.today()
        else:
            compared = date.today()
        return compared > due

    def _annotate_loan(self, row):
        due = self.due_date(row.get("BorrowTime"))
        row["DueDate"] = due.strftime(DATE_FORMAT) if due else "-"
        row["Overdue"] = "Yes" if self.is_overdue(row.get("BorrowTime")) else "No"
        return row

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return message
        return None

    @staticmethod
    def _check_session(student_id):
        """Authentication and permission check: a session must exist; regular users act only on their own account."""
        current = auth_service.current_user
        if current is None:
            return "Please log in before performing circulation operations."
        if not auth_service.is_admin() and current["StudentId"] != student_id:
            return "You can only perform circulation operations on your own account."
        return None

    @staticmethod
    def _delete_reservation(conn, row_id, position, book_id):
        """Remove one reservation and shift the queue behind it forward."""
        conn.execute("DELETE FROM user_book WHERE id = ?", (row_id,))
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )

    # ---------- circulation operations ----------
    def borrow_book(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        error = self._check_session(sid)
        if error:
            return False, error
        today = self._today_str()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessError("User not found. Please check your student ID.")
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise BusinessError("Book not found. Please check the book ID.")
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone() is not None:
                    raise BusinessError("You have already borrowed this book and have not returned it yet.")
                count = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["total"]
                if count >= MAX_BORROW_LIMIT:
                    raise BusinessError(
                        f"Borrowing limit reached: the maximum of {MAX_BORROW_LIMIT} borrowed books "
                        "has been reached and the limit is exceeded. Please return a book first."
                    )
                if book["NumCanBorrow"] <= 0:
                    raise BusinessError(
                        f"Insufficient stock: '{book['BookName']}' has no available copies. "
                        "You can reserve it instead."
                    )
                reservation = conn.execute(
                    "SELECT id, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if reservation is not None:
                    self._delete_reservation(conn, reservation["id"], reservation["BookingState"], bid)
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, today),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrow failed due to a database error. Please try again."
        due = self.due_date(today)
        log_operation("borrow", sid, f"book={bid} due={due}")
        return True, f"Borrow successful! '{title}' borrowed on {today}. Due date: {due.strftime(DATE_FORMAT)}."

    def return_book(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        error = self._check_session(sid)
        if error:
            return False, error
        today = self._today_str()
        next_student = None
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY id LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if record is None:
                    raise BusinessError("No active loan found for this book under the given student ID.")
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE id = ?",
                    (today, record["id"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                next_row = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                if next_row is not None:
                    next_student = next_row["StudentId"]
                late = self.is_overdue(record["BorrowTime"], today)
                title = book["BookName"] if book is not None else bid
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again."

        message = f"Return successful! '{title}' returned on {today}."
        if late:
            message += " Note: the book was returned after the loan period (overdue)."
        if next_student is not None:
            message += " The next reader in the reservation queue has been notified."
            log_operation("notify", next_student, f"book={bid} is available for pickup")
        log_operation("return", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        error = self._check_session(sid)
        if error:
            return False, error
        today = self._today_str()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessError("User not found. Please check your student ID.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    raise BusinessError("Book not found. Please check the book ID.")
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone() is not None:
                    raise BusinessError("You are currently borrowing this book.")
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    raise BusinessError(
                        f"You are already in the reservation queue for this book (queue number {existing['BookingState']})."
                    )
                if book["NumCanBorrow"] > 0:
                    raise BusinessError(
                        f"'{book['BookName']}' has available copies. Please borrow it directly."
                    )
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError("The reservation queue for this book is full.")
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("reserve", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'! Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        error = self._check_session(sid)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if row is None:
                    raise BusinessError("No active reservation found for this book under the given student ID.")
                self._delete_reservation(conn, row["id"], row["BookingState"], bid)
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed due to a database error."
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, "Reservation cancelled successfully."

    # ---------- queries ----------
    def get_user_records(self, student_id):
        sid = _norm(student_id)
        borrowing = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime, u.id",
            (sid,),
        )
        borrowing = [self._annotate_loan(row) for row in borrowing]
        reservations = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BookingState AS QueuePosition, "
            "u.BorrowTime AS ReservedOn, b.NumCanBorrow FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookingState",
            (sid,),
        )
        history = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BorrowTime, u.ReturnTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState = 0 "
            "AND u.ReturnTime IS NOT NULL ORDER BY u.ReturnTime DESC, u.id DESC",
            (sid,),
        )
        return {"borrowing": borrowing, "reservations": reservations, "history": history}

    def get_book_status(self, book_id):
        bid = _norm(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        info = rows[0]
        borrowers = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime, id",
            (bid,),
        )
        info["borrowers"] = [self._annotate_loan(row) for row in borrowers]
        info["queue"] = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueuePosition FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        info["total_loans"] = db_manager.fetch_scalar(
            "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,)
        )
        info["status"] = "Available" if info["NumCanBorrow"] > 0 else "All copies on loan"
        return info

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.id"
        )
        return [self._annotate_loan(row) for row in rows]

    def get_circulation_frequency(self):
        """All books with their total circulation count, most circulated first."""
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, COUNT(u.id) AS LoanCount FROM book b "
            "LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
            "GROUP BY b.BookId, b.BookName ORDER BY LoanCount DESC, b.BookName ASC"
        )

    def get_statistics(self):
        return {
            "total_books": db_manager.fetch_scalar("SELECT COUNT(*) FROM book"),
            "total_users": db_manager.fetch_scalar("SELECT COUNT(*) FROM user"),
            "total_copies": db_manager.fetch_scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book"),
            "available_copies": db_manager.fetch_scalar("SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book"),
            "active_loans": db_manager.fetch_scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"),
            "active_reservations": db_manager.fetch_scalar(
                "SELECT COUNT(*) FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            ),
            "low_stock": db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (LOW_STOCK_THRESHOLD,),
            ),
            "circulation": self.get_circulation_frequency(),
        }


borrow_service = BorrowService()
