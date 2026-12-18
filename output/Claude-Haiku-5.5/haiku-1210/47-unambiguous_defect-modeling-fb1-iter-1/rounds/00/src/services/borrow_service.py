"""Circulation service: borrowing, returning, reservations and loan queries."""
import sqlite3
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text


def _today():
    return date.today()


def due_date_for(borrow_time):
    """Return the due date (date) for a borrow date string, or None if unparsable."""
    try:
        start = date.fromisoformat(str(borrow_time)[:10])
    except (TypeError, ValueError):
        return None
    return start + timedelta(days=LOAN_PERIOD_DAYS)


def _annotate(item):
    due = due_date_for(item.get("BorrowTime"))
    item["DueDate"] = due.isoformat() if due else ""
    item["Overdue"] = bool(due and _today() > due)
    return item


def _limit_for(user):
    return BORROW_LIMITS["admin"] if int(user.get("IsAdmin") or 0) else BORROW_LIMITS["user"]


class BorrowService:
    # ----- helpers -------------------------------------------------------------
    @staticmethod
    def _identity_ok(sid):
        current = auth_service.current_user
        if current is None or int(current.get("IsAdmin") or 0):
            return True
        return current["StudentId"] == sid

    @staticmethod
    def _fetch_user(cursor, sid):
        cursor.execute("SELECT * FROM user WHERE StudentId = ?", (sid,))
        row = cursor.fetchone()
        if row is None:
            raise LookupError("Identity check failed: this student ID is not registered.")
        return dict(row)

    @staticmethod
    def _fetch_book(cursor, bid):
        cursor.execute("SELECT * FROM book WHERE BookId = ?", (bid,))
        row = cursor.fetchone()
        if row is None:
            raise LookupError("Book not found. Please check the book ID.")
        return dict(row)

    @staticmethod
    def _fetch_record(cursor, sid, bid):
        cursor.execute("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        row = cursor.fetchone()
        return dict(row) if row else None

    def _run(self, operation, sid, func):
        try:
            ok, msg = db_manager.run_in_transaction(func)
        except (LookupError, ValueError) as exc:
            log_operation(f"{operation}_rejected", sid, str(exc))
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error(operation, str(exc))
            return False, "A database error occurred. Please try again later."
        if ok:
            log_operation(operation, sid, msg)
        return ok, msg

    # ----- borrowing -----------------------------------------------------------
    def _borrow_tx(self, cursor, sid, bid):
        user = self._fetch_user(cursor, sid)
        book = self._fetch_book(cursor, bid)
        record = self._fetch_record(cursor, sid, bid)
        if record and int(record["BorrowState"] or 0) == 1:
            raise ValueError("You have already borrowed this book. Return it before borrowing again.")
        cursor.execute("SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
        active = cursor.fetchone()["cnt"]
        limit = _limit_for(user)
        if active >= limit:
            raise ValueError(f"Borrowing limit reached: at most {limit} books per account. Return a book first.")
        can = int(book["NumCanBorrow"] or 0)
        booked = int(book["NumBookinged"] or 0)
        position = int(record["BookingState"] or 0) if record else 0
        if can <= 0:
            raise ValueError("Insufficient stock: no copies are available. You can reserve this book instead.")
        if position > 0:
            if can < position:
                raise ValueError(
                    f"Your reservation is queue #{position}; {position - 1} earlier reservation(s) come first."
                )
        elif can <= booked:
            raise ValueError("All remaining copies are held for the reservation queue. You can reserve this book.")

        cursor.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND NumCanBorrow > 0",
            (bid,),
        )
        if cursor.rowcount != 1:
            raise ValueError("Insufficient stock: the last copy was just taken by another user.")
        if position > 0:
            cursor.execute(
                "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                (bid, position),
            )
            cursor.execute(
                "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
                (bid,),
            )
        today = _today()
        if record is None:
            cursor.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today.isoformat()),
            )
        else:
            cursor.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today.isoformat(), sid, bid),
            )
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        return True, (f"Borrowed '{book['BookName']}' successfully. Borrow date: {today.isoformat()}; "
                      f"due date: {due.isoformat()}.")

    def borrow_book(self, student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        if not self._identity_ok(sid):
            return False, "Identity check failed: you can only operate on your own account."
        return self._run("borrow", sid, lambda cursor: self._borrow_tx(cursor, sid, bid))

    # ----- returning -----------------------------------------------------------
    def _return_tx(self, cursor, sid, bid):
        self._fetch_user(cursor, sid)
        record = self._fetch_record(cursor, sid, bid)
        if record is None or int(record["BorrowState"] or 0) != 1:
            raise ValueError("No active loan of this book was found for this student.")
        today = _today().isoformat()
        cursor.execute(
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (today, sid, bid),
        )
        cursor.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND NumCanBorrow < NumStorage",
            (bid,),
        )
        if cursor.rowcount != 1:
            raise ValueError("Return failed: inventory is inconsistent (stock limit reached).")
        book = self._fetch_book(cursor, bid)
        cursor.execute(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState LIMIT 1",
            (bid,),
        )
        nxt = cursor.fetchone()
        message = f"Returned '{book['BookName']}' successfully on {today}."
        if nxt is not None:
            message += (f" Reservation queue: student {nxt['StudentId']} (queue #{nxt['BookingState']}) "
                        f"may now borrow it.")
            log_operation("reservation_notify", nxt["StudentId"], f"'{book['BookName']}' available for pickup")
        return True, message

    def return_book(self, student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        if not self._identity_ok(sid):
            return False, "Identity check failed: you can only operate on your own account."
        return self._run("return", sid, lambda cursor: self._return_tx(cursor, sid, bid))

    # ----- reservations --------------------------------------------------------
    def _reserve_tx(self, cursor, sid, bid):
        self._fetch_user(cursor, sid)
        book = self._fetch_book(cursor, bid)
        record = self._fetch_record(cursor, sid, bid)
        if record and int(record["BorrowState"] or 0) == 1:
            raise ValueError("You are currently borrowing this book; a reservation is not needed.")
        if record and int(record["BookingState"] or 0) > 0:
            raise ValueError(f"You are already in the reservation queue (queue #{record['BookingState']}).")
        can = int(book["NumCanBorrow"] or 0)
        booked = int(book["NumBookinged"] or 0)
        stock = int(book["NumStorage"] or 0)
        if can > booked:
            raise ValueError("Copies are available now. Please borrow the book directly instead of reserving it.")
        if booked >= stock:
            raise ValueError("The reservation queue is full for this book.")
        position = booked + 1
        cursor.execute(
            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        today = _today().isoformat()
        if record is None:
            cursor.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, today, position),
            )
        else:
            cursor.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, BookingState = ?, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, position, sid, bid),
            )
        return True, f"Reserved '{book['BookName']}' successfully. Your queue number is {position}."

    def reserve_book(self, student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        if not self._identity_ok(sid):
            return False, "Identity check failed: you can only operate on your own account."
        return self._run("reserve", sid, lambda cursor: self._reserve_tx(cursor, sid, bid))

    def _cancel_tx(self, cursor, sid, bid):
        record = self._fetch_record(cursor, sid, bid)
        if record is None or int(record["BookingState"] or 0) <= 0:
            raise ValueError("You do not have an active reservation for this book.")
        position = int(record["BookingState"])
        cursor.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        cursor.execute(
            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
            (bid, position),
        )
        cursor.execute(
            "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
            (bid,),
        )
        return True, "Reservation cancelled. The queue has been updated."

    def cancel_reservation(self, student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not self._identity_ok(sid):
            return False, "Identity check failed: you can only operate on your own account."
        return self._run("cancel_reservation", sid, lambda cursor: self._cancel_tx(cursor, sid, bid))

    # ----- queries -------------------------------------------------------------
    def get_user_loans(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]}."""
        sid = clean_text(student_id)
        rows = db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState, "
            "b.BookName, b.Auth FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC",
            (sid,),
        )
        result = {"borrowed": [], "reservations": [], "history": []}
        for row in rows:
            item = dict(row)
            if int(item["BorrowState"] or 0) == 1:
                result["borrowed"].append(_annotate(item))
            elif int(item["BookingState"] or 0) > 0:
                result["reservations"].append(item)
            elif item["ReturnTime"]:
                result["history"].append(item)
        return result

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime"
        )
        return [_annotate(dict(row)) for row in rows]

    def get_reservation_queue(self, book_id=None):
        sql = ("SELECT u.StudentId, u.BookId, b.BookName, u.BookingState FROM user_book u "
               "JOIN book b ON b.BookId = u.BookId WHERE u.BookingState > 0")
        params = ()
        bid = clean_text(book_id)
        if bid:
            sql += " AND u.BookId = ?"
            params = (bid,)
        sql += " ORDER BY u.BookId, u.BookingState"
        return db_manager.execute_query(sql, params)

    def get_book_circulation(self, book_id):
        """Return book details with current borrowers and reservation queue, or None."""
        bid = clean_text(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        borrowers = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (bid,),
        )
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState",
            (bid,),
        )
        total = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
            (bid,),
        )
        return {
            "book": rows[0],
            "borrowers": [_annotate(dict(b)) for b in borrowers],
            "queue": queue,
            "total_borrows": total[0]["cnt"] if total else 0,
        }

    def count_active_loans(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")
        return rows[0]["cnt"] if rows else 0

    def count_reservations(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user_book WHERE BookingState > 0")
        return rows[0]["cnt"] if rows else 0


borrow_service = BorrowService()
