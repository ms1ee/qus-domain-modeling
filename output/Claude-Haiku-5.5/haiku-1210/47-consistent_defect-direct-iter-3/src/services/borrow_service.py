"""Circulation service: borrowing, returning, reservation queues and circulation queries."""
import sqlite3
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER, MAX_COPIES_PER_USER
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _norm(value):
    return "" if value is None else str(value).strip()


def _one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def _count(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return int(row[0]) if row is not None else 0


def _today():
    return date.today().isoformat()


def _due_date(borrow_time):
    start = datetime.strptime(str(borrow_time), "%Y-%m-%d").date()
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


class BorrowService:
    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            raise BusinessError(msg)
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            raise BusinessError(msg)

    @staticmethod
    def _require_user(conn, student_id):
        user = _one(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
        if user is None:
            raise BusinessError("Student ID not found. Please register the student first.")
        return user

    @staticmethod
    def _require_book(conn, book_id):
        book = _one(
            conn,
            "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
            (book_id,),
        )
        if book is None:
            raise BusinessError(f"Book ID '{book_id}' does not exist.")
        return book

    @staticmethod
    def _remove_reservation(conn, record_id, book_id, position):
        """Delete a queued reservation, shift later positions forward and release the queue slot."""
        conn.execute("DELETE FROM user_book WHERE RecordId = ?", (record_id,))
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1 "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
            (book_id, position),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND NumBookinged > 0",
            (book_id,),
        )

    def borrow_book(self, student_id, book_id):
        sid = _norm(student_id)
        bid = _norm(book_id)
        borrow_day = _today()
        name = ""
        try:
            self._validate_ids(sid, bid)
            with db_manager.transaction() as conn:
                user = self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                name = book["BookName"]
                is_admin = int(user["IsAdmin"] or 0) == 1

                if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
                    raise BusinessError(
                        f"Insufficient stock: '{name}' is out of stock. Use 'reserve' to join the waiting queue."
                    )
                copies = _count(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if copies >= MAX_COPIES_PER_USER:
                    raise BusinessError(
                        f"You have already borrowed '{name}' {copies} time(s). "
                        f"A user may hold at most {MAX_COPIES_PER_USER} copies of the same book."
                    )
                active = _count(
                    conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )
                limit = MAX_BORROW_ADMIN if is_admin else MAX_BORROW_USER
                if active >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached ({active}/{limit}). Return a book before borrowing again."
                    )
                reservation = _one(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (sid, bid),
                )
                if reservation is None and book["NumCanBorrow"] - book["NumBookinged"] <= 0:
                    raise BusinessError(
                        f"All available copies of '{name}' are held for users in the reservation queue. "
                        "Use 'reserve' to join the queue."
                    )
                if reservation is not None:
                    self._remove_reservation(conn, reservation["RecordId"], bid, reservation["BookingState"])

                cur = conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumStorage > 0 AND NumCanBorrow > 0",
                    (bid,),
                )
                if cur.rowcount != 1:
                    raise BusinessError(f"Insufficient stock: '{name}' is out of stock.")
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_day),
                )
        except BusinessError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("BORROW", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_BORROW", auth_service.actor_id(), f"student {sid} borrowed book {bid}")
        return True, (f"Borrow successful: '{name}' (ID: {bid}) borrowed by {sid}. "
                      f"Borrow date: {borrow_day}, due date: {_due_date(borrow_day)}.")

    def return_book(self, student_id, book_id):
        sid = _norm(student_id)
        bid = _norm(book_id)
        name = ""
        next_user = None
        try:
            self._validate_ids(sid, bid)
            with db_manager.transaction() as conn:
                self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                name = book["BookName"]
                record = _one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if record is None:
                    raise BusinessError("No active loan of this book was found for this student ID.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (_today(), record["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_user = _one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
        except BusinessError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("RETURN", str(exc))
            return False, DB_ERROR_MESSAGE
        message = f"Return successful: '{name}' (ID: {bid}) returned by {sid}."
        if next_user:
            notified = next_user["StudentId"]
            log_system_event("RESERVATION_NOTICE", f"book {bid} is available for reserved user {notified}")
            message += f" Reservation queue notified: next user is {notified}."
        log_operation("BOOK_RETURN", auth_service.actor_id(), f"student {sid} returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = _norm(student_id)
        bid = _norm(book_id)
        name = ""
        position = 0
        try:
            self._validate_ids(sid, bid)
            with db_manager.transaction() as conn:
                self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                name = book["BookName"]
                existing = _one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is not None:
                    raise BusinessError(f"You are already in the reservation queue for '{name}'.")
                free = book["NumCanBorrow"] - book["NumBookinged"]
                if book["NumCanBorrow"] > 0 and free > 0:
                    raise BusinessError(
                        f"'{name}' has {free} copy(ies) available. Please borrow it directly instead of reserving."
                    )
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError(
                        f"The reservation queue for '{name}' is full "
                        f"(maximum equals the stock quantity: {book['NumStorage']})."
                    )
                position = book["NumBookinged"] + 1
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today(), position),
                )
        except BusinessError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("RESERVE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_RESERVE", auth_service.actor_id(), f"student {sid} reserved {bid} queue={position}")
        return True, f"Reservation successful for '{name}' (ID: {bid}). Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid = _norm(student_id)
        bid = _norm(book_id)
        try:
            self._validate_ids(sid, bid)
            with db_manager.transaction() as conn:
                record = _one(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if record is None:
                    raise BusinessError("No reservation was found for this student and book.")
                self._remove_reservation(conn, record["RecordId"], bid, record["BookingState"])
        except BusinessError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("CANCEL_RESERVE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BOOK_RESERVE_CANCEL", auth_service.actor_id(), f"student {sid} cancelled {bid}")
        return True, "Reservation cancelled."

    def get_user_records(self, student_id):
        """Return {'borrowed', 'reserved', 'history'} lists for a student, or None on error."""
        sid = _norm(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT u.RecordId, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
                "FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? ORDER BY u.BorrowTime, u.RecordId",
                (sid,),
            )
        except DatabaseError:
            return None
        today = _today()
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            if row["BorrowState"] == 1:
                row["DueDate"] = _due_date(row["BorrowTime"])
                row["Overdue"] = "Yes" if row["DueDate"] < today else "No"
                result["borrowed"].append(row)
            elif row["BookingState"] > 0:
                result["reserved"].append(row)
            else:
                result["history"].append(row)
        return result

    def get_book_circulation(self, book_id):
        """Return book details with borrowers, reservation queue and history count, or None."""
        bid = _norm(book_id)
        try:
            books = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                "NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                (bid,),
            )
            if not books:
                return None
            rows = db_manager.execute_query(
                "SELECT u.StudentId, s.Name, u.BorrowTime, u.BorrowState, u.BookingState "
                "FROM user_book u LEFT JOIN user s ON s.StudentId = u.StudentId "
                "WHERE u.BookId = ? ORDER BY u.BorrowState DESC, u.BookingState, u.BorrowTime",
                (bid,),
            )
            borrowers, reservations = [], []
            for row in rows:
                if row["BorrowState"] == 1:
                    row["DueDate"] = _due_date(row["BorrowTime"])
                    borrowers.append(row)
                elif row["BookingState"] > 0:
                    reservations.append(row)
            history = db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState = 0",
                (bid,),
            )
            return {
                "book": books[0],
                "borrowers": borrowers,
                "reservations": reservations,
                "history_count": history[0]["c"] if history else 0,
            }
        except DatabaseError:
            return None

    def list_active_loans(self):
        try:
            return db_manager.execute_query(
                "SELECT u.StudentId, s.Name, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "JOIN user s ON s.StudentId = u.StudentId JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId"
            )
        except DatabaseError:
            return []

    def list_overdue(self):
        today = _today()
        overdue = []
        for row in self.list_active_loans():
            row["DueDate"] = _due_date(row["BorrowTime"])
            if row["DueDate"] < today:
                overdue.append(row)
        return overdue

    def list_reservation_queues(self):
        try:
            return db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BookingState AS QueuePosition, u.StudentId, s.Name "
                "FROM user_book u JOIN book b ON b.BookId = u.BookId JOIN user s ON s.StudentId = u.StudentId "
                "WHERE u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookId, u.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
