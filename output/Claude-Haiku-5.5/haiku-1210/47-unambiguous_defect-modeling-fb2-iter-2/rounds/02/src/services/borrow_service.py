"""Circulation services: borrowing, returning, reservation queues and personal history."""
import sqlite3
from datetime import date, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.errors import BusinessError
from utils.database import db_manager, fetch_one, run
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


def _today_str():
    return date.today().isoformat()


def _due_str(borrow_time_str):
    return (date.fromisoformat(borrow_time_str) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _clean_ids(student_id, book_id):
    sid = "" if student_id is None else str(student_id).strip()
    bid = "" if book_id is None else str(book_id).strip()
    ok, error = validator.validate_student_id(sid)
    if not ok:
        return sid, bid, error
    ok, error = validator.validate_book_id(bid)
    if not ok:
        return sid, bid, error
    return sid, bid, ""


def remove_reservation_in_transaction(conn, student_id, book_id):
    """Remove a user's reservation and close the gap in the queue. Must run inside a transaction."""
    rec = fetch_one(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    if rec is None or int(rec["BookingState"] or 0) <= 0:
        return False
    position = int(rec["BookingState"])
    run(
        conn,
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    run(
        conn,
        """UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP
           WHERE BookId = ? AND BookingState > ?""",
        (book_id, position),
    )
    run(
        conn,
        """UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END,
                           UpdateTime = CURRENT_TIMESTAMP
           WHERE BookId = ?""",
        (book_id,),
    )
    return True


class BorrowService:
    def _check_session(self, sid):
        """Identity check: a logged-in session must exist and belong to the student (or be an admin)."""
        session = auth_service.current_user
        if session is None:
            return "Authentication required: please log in before borrowing."
        if not auth_service.is_admin() and session["StudentId"] != sid:
            return "Identity verification failed: you can only borrow books for your own account."
        return ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error
        session_error = self._check_session(sid)
        if session_error:
            return False, session_error

        outcome = {}
        try:
            with db_manager.transaction() as conn:
                # Identity verification
                user = fetch_one(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("Identity verification failed: this student ID is not registered.")

                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError(f"Book '{bid}' was not found.")

                rec = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))

                # Duplicate borrowing check
                if rec is not None and int(rec["BorrowState"] or 0) == 1:
                    raise BusinessError(
                        f"Duplicate borrow: you already have '{book['BookName']}' on loan "
                        f"(due {_due_str(rec['BorrowTime'])})."
                    )

                # Inventory check and reservation priority
                queue_pos = int(rec["BookingState"] or 0) if rec is not None else 0
                can_borrow = int(book["NumCanBorrow"] or 0)
                reserved = int(book["NumBookinged"] or 0)
                if queue_pos > 0:
                    if queue_pos > can_borrow:
                        raise BusinessError(
                            f"You are #{queue_pos} in the reservation queue; no copy is available for you yet."
                        )
                else:
                    if can_borrow <= 0:
                        raise BusinessError(
                            "Insufficient stock: this book is currently out of stock. You can reserve it instead."
                        )
                    if can_borrow - reserved <= 0:
                        raise BusinessError(
                            "All available copies are held for users in the reservation queue. Please reserve instead."
                        )

                # Borrowing limit check
                is_admin = int(user["IsAdmin"] or 0) == 1
                limit = BORROW_LIMIT_ADMIN if is_admin else BORROW_LIMIT_USER
                active = int(fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["c"])
                if active >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached: you may hold at most {limit} book(s) at a time "
                        f"(currently {active})."
                    )

                if queue_pos > 0:
                    remove_reservation_in_transaction(conn, sid, bid)

                today = _today_str()
                if rec is not None:
                    run(
                        conn,
                        """UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1,
                                                BookingState = 0, UpdateTime = CURRENT_TIMESTAMP
                           WHERE StudentId = ? AND BookId = ?""",
                        (today, sid, bid),
                    )
                else:
                    run(
                        conn,
                        """INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState)
                           VALUES (?, ?, ?, NULL, 1, 0)""",
                        (sid, bid, today),
                    )

                run(
                    conn,
                    """UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1,
                                       UpdateTime = CURRENT_TIMESTAMP
                       WHERE BookId = ?""",
                    (bid,),
                )
                outcome.update(title=book["BookName"], due=_due_str(today), count=active + 1, limit=limit)
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrow failed because of a database error. Please try again."

        log_operation("BORROW", sid, f"book={bid} due={outcome['due']}")
        return True, (
            f"Borrow successful! '{outcome['title']}' (ID: {bid}) is on loan to {sid}.\n"
            f"Due date: {outcome['due']}  |  Current loans: {outcome['count']}/{outcome['limit']}"
        )

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error

        outcome = {}
        try:
            with db_manager.transaction() as conn:
                rec = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if rec is None or int(rec["BorrowState"] or 0) != 1:
                    raise BusinessError("Return rejected: this book is not currently on loan to you.")

                book = fetch_one(conn, "SELECT BookName, NumBookinged FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError(f"Book '{bid}' was not found.")

                today = _today_str()
                run(
                    conn,
                    """UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP
                       WHERE StudentId = ? AND BookId = ?""",
                    (today, sid, bid),
                )
                run(
                    conn,
                    """UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1,
                                       UpdateTime = CURRENT_TIMESTAMP
                       WHERE BookId = ?""",
                    (bid,),
                )

                overdue_days = (date.today() - date.fromisoformat(rec["BorrowTime"])).days - LOAN_PERIOD_DAYS
                head = None
                if int(book["NumBookinged"] or 0) > 0:
                    head = fetch_one(
                        conn,
                        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1",
                        (bid,),
                    )
                outcome.update(title=book["BookName"], today=today, overdue=overdue_days,
                               head=head["StudentId"] if head else None)
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, "Return failed because of a database error. Please try again."

        message = f"Return successful! '{outcome['title']}' (ID: {bid}) returned on {outcome['today']}."
        if outcome["overdue"] > 0:
            message += f"\nNote: the book was returned {outcome['overdue']} day(s) overdue."
        if outcome["head"]:
            log_system_event(
                "RESERVATION_READY",
                f"book={bid} copy available for student={outcome['head']}",
            )
            message += (
                f"\nReservation queue: student {outcome['head']} (position 1) has been notified "
                "that a copy is available."
            )
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Place a user in the reservation queue for an out-of-stock book. Returns (bool, str)."""
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error

        outcome = {}
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("Identity verification failed: this student ID is not registered.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError(f"Book '{bid}' was not found.")

                rec = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if rec is not None and int(rec["BorrowState"] or 0) == 1:
                    raise BusinessError("You already have this book on loan; no reservation is needed.")
                if rec is not None and int(rec["BookingState"] or 0) > 0:
                    raise BusinessError(
                        f"You are already in the reservation queue for this book (position {rec['BookingState']})."
                    )

                can_borrow = int(book["NumCanBorrow"] or 0)
                reserved = int(book["NumBookinged"] or 0)
                if can_borrow - reserved > 0:
                    raise BusinessError("Copies are currently available. Please borrow the book directly.")

                loans_out = int(fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )["c"])
                if loans_out == 0:
                    raise BusinessError("No copies of this book are on loan, so it cannot be reserved.")

                position = reserved + 1
                if position > loans_out:
                    raise BusinessError(f"The reservation queue is full ({loans_out} position(s) available).")

                today = _today_str()
                if rec is not None:
                    run(
                        conn,
                        """UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP
                           WHERE StudentId = ? AND BookId = ?""",
                        (position, sid, bid),
                    )
                else:
                    run(
                        conn,
                        """INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState)
                           VALUES (?, ?, ?, NULL, 0, ?)""",
                        (sid, bid, today, position),
                    )
                run(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                outcome.update(title=book["BookName"], position=position)
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed because of a database error. Please try again."

        log_operation("RESERVE", sid, f"book={bid} queue={outcome['position']}")
        return True, (
            f"Reservation successful! You are queued for '{outcome['title']}' (ID: {bid}).\n"
            f"Queue number: {outcome['position']}"
        )

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and move later users forward. Returns (bool, str)."""
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if not remove_reservation_in_transaction(conn, sid, bid):
                    raise BusinessError("No active reservation was found for this book.")
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed because of a database error."
        log_operation("RESERVE_CANCEL", sid, f"book={bid}")
        return True, f"Reservation for book '{bid}' has been cancelled."

    def get_user_circulation(self, student_id):
        """Return a user's borrowed items, reservations and past returns, grouped by category."""
        result = {"borrowed": [], "reserved": [], "history": []}
        sid = "" if student_id is None else str(student_id).strip()
        if not sid:
            return result
        rows = db_manager.execute_query(
            """
            SELECT u.StudentId, u.BookId, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState,
                   b.BookName, b.Auth
            FROM user_book u
            JOIN book b ON b.BookId = u.BookId
            WHERE u.StudentId = ?
            ORDER BY u.BorrowTime DESC, u.BookId
            """,
            (sid,),
        )
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                result["history"].append(row)
        return result


borrow_service = BorrowService()
