"""Circulation management: borrowing, returning, reservation queue and status queries."""
import sqlite3
from datetime import date, timedelta

from config.settings import BUSINESS_RULES
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_dicts
from utils.logger import log_error, log_operation

LOAN_DAYS = BUSINESS_RULES["loan_period_days"]


def _ids(student_id, book_id):
    return str(student_id or "").strip(), str(book_id or "").strip()


class BorrowService:
    # ----- helpers ---------------------------------------------------------
    def _check_identity(self, student_id):
        if not auth_service.is_logged_in():
            return False, "Authentication required: please log in before using circulation functions."
        sid = str(student_id or "").strip()
        if sid != auth_service.current_user["StudentId"] and not auth_service.is_admin():
            return False, "Access denied: you can only operate on your own account."
        return True, ""

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    @staticmethod
    def _find_record(conn, sid, bid):
        rows = fetch_dicts(
            conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
        )
        return rows[0] if rows else None

    @staticmethod
    def _count_active(conn, sid):
        return fetch_dicts(
            conn,
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (sid,),
        )[0]["cnt"]

    @staticmethod
    def _renumber_queue(conn, bid):
        rows = fetch_dicts(
            conn,
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState",
            (bid,),
        )
        for position, row in enumerate(rows, start=1):
            conn.execute(
                "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                (position, row["StudentId"], bid),
            )

    @staticmethod
    def _decorate_due(row):
        try:
            due = date.fromisoformat(str(row["BorrowTime"])) + timedelta(days=LOAN_DAYS)
        except (TypeError, ValueError):
            due = None
        row["DueDate"] = due.isoformat() if due else "-"
        row["Overdue"] = "YES" if due and date.today() > due else "no"
        return row

    def _run(self, action_name, func):
        """Run a transactional operation; business rejections become (False, message)."""
        try:
            with db_manager.transaction() as conn:
                message = func(conn)
        except ValueError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error(action_name, str(exc))
            return False, "The operation failed because of a database error. Please try again."
        return True, message

    # ----- borrowing -------------------------------------------------------
    def _borrow_in_transaction(self, conn, sid, bid, today):
        users = fetch_dicts(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        if not users:
            raise ValueError("User account not found.")
        books = fetch_dicts(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if not books:
            raise ValueError(f"Book ID '{bid}' does not exist.")
        book = books[0]
        if book["NumStorage"] <= 0:
            raise ValueError(f"'{book['BookName']}' has no stock and cannot be borrowed.")
        record = self._find_record(conn, sid, bid)
        if record and record["BorrowState"] == 1:
            raise ValueError("You have already borrowed this book.")
        has_reservation = bool(record and record["BookingState"] > 0)
        if book["NumCanBorrow"] <= 0:
            raise ValueError(
                "Insufficient stock: all copies are currently on loan. You may reserve this book instead."
            )
        if not has_reservation and book["NumCanBorrow"] <= book["NumBookinged"]:
            raise ValueError("All available copies are held for users in the reservation queue.")
        is_admin = int(users[0]["IsAdmin"] or 0) == 1
        limit = BUSINESS_RULES["max_borrow_admin"] if is_admin else BUSINESS_RULES["max_borrow_regular"]
        active = self._count_active(conn, sid)
        if active >= limit:
            role = "administrators" if is_admin else "regular users"
            raise ValueError(f"Borrowing limit reached: {role} may hold at most {limit} books.")

        conn.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ?",
            (bid,),
        )
        if record:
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
        if has_reservation:
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,)
            )
            self._renumber_queue(conn, bid)
        due = (date.fromisoformat(today) + timedelta(days=LOAN_DAYS)).isoformat()
        remaining = limit - active - 1
        log_operation("book_borrow", sid, f"borrowed {bid}, due {due}")
        return (
            f"Borrow successful! '{book['BookName']}' ({bid}) is due on {due} "
            f"({LOAN_DAYS} days). Remaining borrow quota: {remaining}."
        )

    def borrow_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        sid, bid = _ids(student_id, book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        today = date.today().isoformat()
        return self._run("book_borrow", lambda conn: self._borrow_in_transaction(conn, sid, bid, today))

    # ----- returning -------------------------------------------------------
    def _return_in_transaction(self, conn, sid, bid, today):
        record = self._find_record(conn, sid, bid)
        if not record or record["BorrowState"] != 1:
            raise ValueError("No active loan of this book was found for the account.")
        books = fetch_dicts(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
        if not books:
            raise ValueError("Book not found.")
        conn.execute(
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (today, sid, bid),
        )
        conn.execute(
            "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        message = f"Return successful! '{books[0]['BookName']}' ({bid}) has been returned."
        try:
            overdue = (date.today() - date.fromisoformat(str(record["BorrowTime"]))).days > LOAN_DAYS
        except ValueError:
            overdue = False
        if overdue:
            message += " Note: the book was returned after the loan period."
        next_user = fetch_dicts(
            conn,
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState LIMIT 1",
            (bid,),
        )
        if next_user:
            waiting = next_user[0]["StudentId"]
            message += f" Next in the reservation queue: student {waiting} has been notified."
            log_operation("reservation_notify", waiting, f"book {bid} is available")
        log_operation("book_return", sid, f"returned {bid}")
        return message

    def return_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        sid, bid = _ids(student_id, book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        today = date.today().isoformat()
        return self._run("book_return", lambda conn: self._return_in_transaction(conn, sid, bid, today))

    # ----- reservations ----------------------------------------------------
    def _reserve_in_transaction(self, conn, sid, bid, today):
        users = fetch_dicts(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
        if not users:
            raise ValueError("User account not found.")
        books = fetch_dicts(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if not books:
            raise ValueError(f"Book ID '{bid}' does not exist.")
        book = books[0]
        record = self._find_record(conn, sid, bid)
        if record and record["BorrowState"] == 1:
            raise ValueError("You currently have this book on loan; no reservation is needed.")
        if record and record["BookingState"] > 0:
            raise ValueError(
                f"You are already in the reservation queue at position {record['BookingState']}."
            )
        if book["NumCanBorrow"] > 0:
            raise ValueError("Copies are available now. Please borrow the book instead of reserving it.")
        if book["NumStorage"] <= 0:
            raise ValueError("This book has no registered copies and cannot be reserved.")
        if book["NumBookinged"] >= book["NumStorage"]:
            raise ValueError("The reservation queue for this book is full.")
        position = book["NumBookinged"] + 1
        if record:
            conn.execute(
                "UPDATE user_book SET BookingState = ?, BorrowTime = ?, ReturnTime = NULL, "
                "BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (position, today, sid, bid),
            )
        else:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, today, position),
            )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ?",
            (bid,),
        )
        log_operation("book_reserve", sid, f"reserved {bid} at queue position {position}")
        return (
            f"Reservation successful! You are number {position} in the queue for "
            f"'{book['BookName']}' ({bid})."
        )

    def reserve_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        sid, bid = _ids(student_id, book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        today = date.today().isoformat()
        return self._run("book_reserve", lambda conn: self._reserve_in_transaction(conn, sid, bid, today))

    def cancel_reservation(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        sid, bid = _ids(student_id, book_id)

        def action(conn):
            record = self._find_record(conn, sid, bid)
            if not record or record["BookingState"] <= 0:
                raise ValueError("No reservation for this book was found for the account.")
            conn.execute(
                "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE StudentId = ? AND BookId = ?",
                (sid, bid),
            )
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (bid,),
            )
            self._renumber_queue(conn, bid)
            log_operation("reservation_cancel", sid, f"cancelled reservation for {bid}")
            return "Reservation cancelled. The queue has been updated."

        return self._run("reservation_cancel", action)

    # ----- queries ---------------------------------------------------------
    def get_user_circulation(self, student_id):
        sid = str(student_id or "").strip()
        rows = self._query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (sid,),
        )
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if row["BorrowState"] == 1:
                result["borrowed"].append(self._decorate_due(row))
            elif row["BookingState"] and row["BookingState"] > 0:
                row["QueuePosition"] = row["BookingState"]
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                result["returned"].append(row)
        return result

    def get_active_loans(self):
        rows = self._query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        return [self._decorate_due(row) for row in rows]

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Overdue"] == "YES"]

    def get_reservation_queue(self):
        return self._query(
            "SELECT ub.BookId, b.BookName, ub.StudentId, ub.BookingState AS QueuePosition "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )

    def get_book_status(self, book_id):
        bid = str(book_id or "").strip()
        books = self._query(
            "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
            "NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
            (bid,),
        )
        if not books:
            return None
        loans = self._query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime",
            (bid,),
        )
        queue = self._query(
            "SELECT StudentId, BookingState AS QueuePosition FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        return {"book": books[0], "loans": loans, "queue": queue}


borrow_service = BorrowService()
