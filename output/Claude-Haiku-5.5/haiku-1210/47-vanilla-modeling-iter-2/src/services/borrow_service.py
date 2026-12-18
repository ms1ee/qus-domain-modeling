"""Circulation service: borrowing, returning, reservation queue and loan history."""
from datetime import date, timedelta

from config.settings import LOAN_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from models.entities import Book
from services.auth_service import auth_service
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _today():
    return date.today().isoformat()


class BorrowService:
    @staticmethod
    def borrow_limit(is_admin):
        return MAX_BORROW_ADMIN if is_admin else MAX_BORROW_USER

    @staticmethod
    def _login_error(student_id=None, allow_admin=False):
        user = auth_service.current_user
        if user is None:
            return "Authentication required: please log in before using circulation functions."
        if student_id is not None and user.student_id != student_id:
            if not (allow_admin and user.admin):
                return "You can only perform circulation actions on your own account."
        return None

    @staticmethod
    def _fetch_book(conn, book_id):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if row is None:
            raise BusinessError("Book not found.")
        return row

    @staticmethod
    def _fetch_record(conn, student_id, book_id):
        return conn.execute(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
        ).fetchone()

    @staticmethod
    def _count_active(conn, student_id):
        return conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        ).fetchone()["c"]

    def borrow_book(self, student_id, book_id):
        err = self._login_error(student_id)
        if err:
            return False, err
        sid = validator._text(student_id)
        bid = validator._text(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg

        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, bid)
                user_row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user_row is None:
                    raise BusinessError("User account not found.")
                if (book["NumCanBorrow"] or 0) <= 0:
                    raise BusinessError(
                        f"Insufficient stock: '{book['BookName']}' is currently out of stock. "
                        "You can reserve it instead."
                    )
                existing = self._fetch_record(conn, sid, bid)
                if existing and existing["BorrowState"] == 1:
                    raise BusinessError("You have already borrowed this book.")
                if existing and existing["BookingState"] > 0:
                    raise BusinessError(
                        f"You already have a reservation for this book (queue number {existing['BookingState']})."
                    )
                limit = self.borrow_limit(user_row["IsAdmin"] == 1)
                if self._count_active(conn, sid) >= limit:
                    raise BusinessError(f"Borrowing limit reached: you may hold at most {limit} books.")

                today = _today()
                if existing:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                book_name = book["BookName"]
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)

        log_operation("borrow", sid, f"borrowed book {bid}")
        due = (date.today() + timedelta(days=LOAN_DAYS)).isoformat()
        return True, f"Book '{book_name}' borrowed successfully. Due date: {due}."

    def reserve_book(self, student_id, book_id):
        err = self._login_error(student_id)
        if err:
            return False, err
        sid = validator._text(student_id)
        bid = validator._text(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg

        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, bid)
                if (book["NumCanBorrow"] or 0) > 0:
                    raise BusinessError("This book is currently available. Please borrow it directly.")
                existing = self._fetch_record(conn, sid, bid)
                if existing and existing["BorrowState"] == 1:
                    raise BusinessError("You have already borrowed this book.")
                if existing and existing["BookingState"] > 0:
                    raise BusinessError(
                        f"You already have a reservation for this book (queue number {existing['BookingState']})."
                    )
                queue = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()["c"]
                loaned = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                capacity = (book["NumStorage"] or 0) + loaned
                if queue >= capacity:
                    raise BusinessError("The reservation queue for this book is full.")
                position = queue + 1
                today = _today()
                if existing:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)

        log_operation("reserve", sid, f"reserved book {bid} queue={position}")
        return True, f"Reservation successful. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        err = self._login_error(student_id)
        if err:
            return False, err
        sid = validator._text(student_id)
        bid = validator._text(book_id)
        try:
            with db_manager.transaction() as conn:
                existing = self._fetch_record(conn, sid, bid)
                if existing is None or (existing["BookingState"] or 0) <= 0:
                    raise BusinessError("No active reservation was found for this book.")
                position = existing["BookingState"]
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                )
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                    (bid, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (bid,)
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("cancel_reservation", sid, f"cancelled reservation for book {bid}")
        return True, "Your reservation has been cancelled."

    def return_book(self, student_id, book_id):
        err = self._login_error(student_id, allow_admin=True)
        if err:
            return False, err
        sid = validator._text(student_id)
        bid = validator._text(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg

        notice = None
        try:
            with db_manager.transaction() as conn:
                book = self._fetch_book(conn, bid)
                existing = self._fetch_record(conn, sid, bid)
                if existing is None or existing["BorrowState"] != 1:
                    raise BusinessError("No active loan of this book was found on this account.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (_today(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                notice = self._process_reservation_queue(conn, bid)
                book_name = book["BookName"]
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)

        log_operation("return", sid, f"returned book {bid}")
        message = f"Book '{book_name}' returned successfully."
        if notice:
            message += " " + notice
        return True, message

    def _process_reservation_queue(self, conn, book_id):
        """Assign a returned copy to the first eligible reserved user, in queue order."""
        book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if book is None or (book["NumCanBorrow"] or 0) <= 0:
            return None
        queue = conn.execute(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState ASC",
            (book_id,),
        ).fetchall()
        for entry in queue:
            sid = entry["StudentId"]
            position = entry["BookingState"]
            user_row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user_row is None:
                continue
            if self._count_active(conn, sid) >= self.borrow_limit(user_row["IsAdmin"] == 1):
                continue
            conn.execute(
                "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (_today(), sid, book_id),
            )
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                (book_id, position),
            )
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (book_id,),
            )
            log_operation("auto_assign", sid, f"reserved copy of {book_id} assigned (queue position {position})")
            return f"Notice: the returned copy was assigned to student {sid} (reservation queue position {position})."
        return None

    def get_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'past': [...]} for a user."""
        rows = db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState, "
            "b.BookName, b.Auth FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC",
            (validator._text(student_id),),
        )
        return {
            "current": [r for r in rows if r["BorrowState"] == 1],
            "reservations": sorted([r for r in rows if (r["BookingState"] or 0) > 0],
                                   key=lambda r: r["BookingState"]),
            "past": [r for r in rows if r["BorrowState"] == 0 and (r["BookingState"] or 0) == 0
                     and r["ReturnTime"]],
        }

    def get_book_circulation(self, book_id):
        """Return {'book': Book, 'loans': [...], 'reservations': [...]} or None if not found."""
        bid = validator._text(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        records = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BorrowTime, ub.BorrowState, ub.BookingState, us.Name AS UserName "
            "FROM user_book ub LEFT JOIN user us ON us.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? ORDER BY ub.BorrowTime",
            (bid,),
        )
        return {
            "book": Book.from_row(rows[0]),
            "loans": [r for r in records if r["BorrowState"] == 1],
            "reservations": sorted([r for r in records if (r["BookingState"] or 0) > 0],
                                   key=lambda r: r["BookingState"]),
        }

    def list_active_loans(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, us.Name AS UserName, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user us ON us.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )


borrow_service = BorrowService()
