"""Circulation services: borrowing, returning, reservation queue and loan queries."""
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS, MAX_COPIES_PER_USER
from models.entities import Circulation
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _row(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _due_date(borrow_time_text):
    return (date.fromisoformat(borrow_time_text) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


class BorrowService:
    @staticmethod
    def _check_ids(student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        return validator.validate_book_id(book_id)

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (bool success, str message).

        Requires a logged-in session. Regular users may only borrow for their own
        student ID; administrators may borrow for any registered student.
        Reservation holders are served first; other readers may only borrow
        copies that are not held for the reservation queue.
        """
        current = auth_service.current_user
        if current is None:
            return False, "You must log in before borrowing books."
        ok, error = self._check_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        if not current.is_admin and sid != current.studentId:
            return False, "Regular users can only borrow books for their own account."
        today = date.today()
        due = (today + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        detail = ""
        try:
            with db_manager.transaction() as conn:
                user = _row(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError(f"Student ID {sid} is not registered. Please register first.")
                book = _row(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError(f"Book ID {bid} does not exist.")
                book_name = book["BookName"]
                limit = BORROW_LIMITS["admin" if int(user["IsAdmin"] or 0) == 1 else "user"]
                active = _rows(conn, "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                               (sid,))
                if len(active) >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached: you can hold at most {limit} books. Please return a book first.")
                copies = sum(1 for r in active if r["BookId"] == bid)
                if copies >= MAX_COPIES_PER_USER:
                    raise BusinessError(
                        f"This book has already been borrowed by the current user "
                        f"(at most {MAX_COPIES_PER_USER} copy per user).")
                can_borrow = int(book["NumCanBorrow"] or 0)
                booked = int(book["NumBookinged"] or 0)
                reservation = _row(conn,
                                   "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                                   "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                if reservation is not None:
                    position = int(reservation["BookingState"])
                    if can_borrow < position:
                        raise BusinessError(
                            f"You are queue number {position} for this book; no copy has been released to you yet.")
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ? WHERE RecordId = ?",
                        (today.isoformat(), reservation["RecordId"]))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (bid, position))
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1 "
                        "WHERE BookId = ?", (bid,))
                    detail = "Your reservation has been fulfilled."
                else:
                    if can_borrow <= 0:
                        raise BusinessError(
                            "Insufficient stock: this book is out of stock. You can reserve it to join the waiting queue.")
                    if can_borrow - booked <= 0:
                        raise BusinessError(
                            "All available copies are held for readers in the reservation queue. "
                            "You can reserve this book to join the queue.")
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, 1, 0)", (sid, bid, today.isoformat()))
                    conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1 WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BORROW", sid, f"borrowed book {bid} ('{book_name}')")
        return True, f"Borrowing successful! '{book_name}' is due on {due}. {detail}".strip()

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (bool success, str message)."""
        ok, error = self._check_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                loan = _row(conn,
                            "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                            "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1", (sid, bid))
                if loan is None:
                    raise BusinessError("No active loan of this book was found for this student ID.")
                conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ? WHERE RecordId = ?",
                             (today, loan["RecordId"]))
                conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow + 1 WHERE BookId = ?", (bid,))
                book = _row(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                next_reader = _row(conn,
                                   "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                                   "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        title = book["BookName"] if book else bid
        message = f"Return successful! '{title}' was returned on {today}."
        if next_reader is not None:
            message += (f" Notification: reader {next_reader['StudentId']} (queue number 1) "
                        f"may now borrow this book.")
        log_operation("RETURN", sid, f"returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the waiting queue for a book that is out of stock. Returns (bool, str)."""
        ok, error = self._check_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                user = _row(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError(f"Student ID {sid} is not registered.")
                book = _row(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError(f"Book ID {bid} does not exist.")
                can_borrow = int(book["NumCanBorrow"] or 0)
                booked = int(book["NumBookinged"] or 0)
                stock = int(book["NumStorage"] or 0)
                if can_borrow - booked > 0:
                    raise BusinessError("Copies are available now. Please borrow the book directly.")
                existing = _row(conn,
                                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                                "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                if existing is not None:
                    raise BusinessError(
                        f"You are already in the queue for this book (queue number {existing['BookingState']}).")
                if booked >= stock:
                    raise BusinessError("The reservation queue for this book is full.")
                position = booked + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)", (sid, bid, date.today().isoformat(), position))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"reserved book {bid} queue={position}")
        return True, (f"Reservation successful! You are queue number {position} for "
                      f"'{book['BookName']}'. You can borrow it when a copy is returned.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel a waiting reservation and move up the rest of the queue."""
        ok, error = self._check_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                res = _row(conn,
                           "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                           "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                if res is None:
                    raise BusinessError("No reservation was found for this student ID and book.")
                position = int(res["BookingState"])
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (res["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (bid, position))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", sid, f"cancelled reservation for book {bid}")
        return True, "Reservation cancelled. The queue has been updated."

    @staticmethod
    def _loan_view(row):
        due = _due_date(row["BorrowTime"])
        return {
            "student_id": row["StudentId"],
            "book_id": row["BookId"],
            "title": row["BookName"],
            "borrow_time": row["BorrowTime"],
            "due_date": due,
            "overdue": date.today().isoformat() > due,
        }

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]}."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT r.*, b.BookName FROM user_book r JOIN book b ON b.BookId = r.BookId "
            "WHERE r.StudentId = ? ORDER BY r.RecordId", (sid,))
        result = {"borrowed": [], "reservations": [], "history": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(self._loan_view(row))
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append({
                    "book_id": row["BookId"],
                    "title": row["BookName"],
                    "borrow_time": row["BorrowTime"],
                    "queue_position": int(row["BookingState"]),
                })
            else:
                result["history"].append({
                    "book_id": row["BookId"],
                    "title": row["BookName"],
                    "borrow_time": row["BorrowTime"],
                    "return_time": row["ReturnTime"] or "",
                })
        return result

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT r.StudentId, r.BookId, r.BorrowTime, b.BookName FROM user_book r "
            "JOIN book b ON b.BookId = r.BookId WHERE r.BorrowState = 1 ORDER BY r.BorrowTime, r.RecordId")
        return [self._loan_view(r) for r in rows]

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan["overdue"]]

    def get_book_circulation(self, book_id):
        """All circulation records (loans, reservations, returns) of one book."""
        rows = db_manager.execute_query(
            "SELECT * FROM user_book WHERE BookId = ? ORDER BY RecordId", (str(book_id or "").strip(),))
        return [Circulation.from_row(r) for r in rows]


borrow_service = BorrowService()
