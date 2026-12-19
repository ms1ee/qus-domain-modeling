"""Circulation: borrowing, returning, reservation queue and circulation queries."""
import datetime

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS, MAX_COPIES_PER_BOOK
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def _today():
    return datetime.date.today()


def _parse_date(text):
    try:
        return datetime.datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _one(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def _annotate_loan(row, today):
    """Add 'due_date' and 'status' (On loan / Overdue) to an active loan row."""
    borrowed = _parse_date(row.get("BorrowTime"))
    if borrowed is None:
        row["due_date"] = "-"
        row["status"] = "On loan"
        return row
    due = borrowed + datetime.timedelta(days=LOAN_PERIOD_DAYS)
    row["due_date"] = due.isoformat()
    row["status"] = "Overdue" if today > due else "On loan"
    return row


class BorrowService:
    # ---------- borrow ----------
    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (bool success, str message).

        No login is required. The borrower is identified by the student ID entered.
        A regular user who is logged in may only borrow under their own student ID;
        administrators may borrow on behalf of students.
        """
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        current = auth_service.current_user
        if current is not None and current.get("IsAdmin") != 1 and current["StudentId"] != sid:
            return False, "Identity check failed: you can only borrow books under your own student ID."
        try:
            with db_manager.transaction() as conn:
                result = self._borrow_in_tx(conn, sid, bid)
        except DatabaseError as exc:
            return False, str(exc)
        if result[0]:
            log_operation("BORROW", sid, f"borrowed book {bid}")
        return result

    def _borrow_in_tx(self, conn, sid, bid):
        user = _one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        if user is None:
            return False, f"Student ID '{sid}' is not registered. Please register first."
        book = _one(conn, "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged "
                          "FROM book WHERE BookId = ?", (bid,))
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        title = book["BookName"]

        # Duplicate borrowing check (runs before the stock check).
        same = _one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 1", (sid, bid))["c"]
        if same >= MAX_COPIES_PER_BOOK:
            return False, (f"This book has already been borrowed by the current user: '{title}' "
                           f"is on loan to {sid} ({same} copies). At most {MAX_COPIES_PER_BOOK} "
                           f"copies of the same book may be borrowed.")

        # Inventory check.
        if book["NumCanBorrow"] <= 0:
            return False, f"Insufficient stock: '{title}' is currently out of stock. You may reserve it instead."
        reservation = _one(conn,
                           "SELECT LoanId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                           "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1", (sid, bid))
        if reservation is None and book["NumCanBorrow"] - book["NumBookinged"] <= 0:
            return False, ("All available copies are reserved for users in the queue. "
                           "Please reserve the book instead.")

        # Borrowing limit check.
        limit = BORROW_LIMIT_ADMIN if int(user["IsAdmin"] or 0) == 1 else BORROW_LIMIT_USER
        active = _one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                      (sid,))["c"]
        if active >= limit:
            return False, f"Borrowing limit reached: you may hold at most {limit} books. Return a book first."

        today = _today()
        if reservation is not None:
            # The user's reservation is fulfilled: convert it into a loan and leave the queue.
            old_position = reservation["BookingState"]
            conn.execute("UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                         "ReturnTime = NULL WHERE LoanId = ?", (today.isoformat(), reservation["LoanId"]))
            conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                         "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (bid, old_position))
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                         "NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
        else:
            conn.execute("INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                         "VALUES (?, ?, ?, 1, 0)", (sid, bid, today.isoformat()))
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1 WHERE BookId = ?", (bid,))
        due = today + datetime.timedelta(days=LOAN_PERIOD_DAYS)
        return True, (f"Borrow successful: '{title}' (ID: {bid}). "
                      f"Borrow date: {today.isoformat()}. Due date: {due.isoformat()}.")

    # ---------- return ----------
    def return_book(self, student_id, book_id):
        """Return one copy. Returns (bool success, str message)."""
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                result = self._return_in_tx(conn, sid, bid)
        except DatabaseError as exc:
            return False, str(exc)
        if result[0]:
            log_operation("RETURN", sid, f"returned book {bid}")
        return result

    def _return_in_tx(self, conn, sid, bid):
        loan = _one(conn, "SELECT LoanId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 1 ORDER BY LoanId LIMIT 1", (sid, bid))
        if loan is None:
            return False, "No active loan found for this student ID and book ID."
        book = _one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        today = _today()
        conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ? WHERE LoanId = ?",
                     (today.isoformat(), loan["LoanId"]))
        conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow + 1 WHERE BookId = ?", (bid,))
        message = f"Return successful: '{book['BookName']}' (ID: {bid}) returned on {today.isoformat()}."
        borrowed = _parse_date(loan["BorrowTime"])
        if borrowed is not None:
            days = (today - borrowed).days
            if days > LOAN_PERIOD_DAYS:
                message += f" Note: returned overdue ({days} days after borrowing)."
        nxt = _one(conn, "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                         "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
        if nxt is not None:
            message += (f"\nNotification: student {nxt['StudentId']} (queue position "
                        f"{nxt['BookingState']}) can now borrow this book.")
            log_system_event("RESERVATION_NOTIFY", f"book {bid} available for {nxt['StudentId']}")
        return True, message

    # ---------- reservation ----------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, message)."""
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                result = self._reserve_in_tx(conn, sid, bid)
        except DatabaseError as exc:
            return False, str(exc)
        if result[0]:
            log_operation("RESERVE", sid, f"reserved book {bid}")
        return result

    def _reserve_in_tx(self, conn, sid, bid):
        user = _one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
        if user is None:
            return False, f"Student ID '{sid}' is not registered."
        book = _one(conn, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,))
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        if book["NumCanBorrow"] - book["NumBookinged"] > 0:
            return False, "The book is currently available. Please borrow it instead of reserving."
        if book["NumBookinged"] >= book["NumStorage"]:
            return False, (f"The reservation queue is full ({book['NumBookinged']} reservations "
                           f"for {book['NumStorage']} copies).")
        existing = _one(conn, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                              "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
        if existing is not None:
            return False, f"You are already in the reservation queue (position {existing['BookingState']})."
        position = book["NumBookinged"] + 1
        conn.execute("INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                     "VALUES (?, ?, ?, 0, ?)", (sid, bid, _today().isoformat(), position))
        conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
        return True, (f"Reservation successful for '{book['BookName']}'. "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (bool, message)."""
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        try:
            with db_manager.transaction() as conn:
                res = _one(conn, "SELECT LoanId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                                 "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
                if res is None:
                    return False, "You have no reservation for this book."
                conn.execute("DELETE FROM user_book WHERE LoanId = ?", (res["LoanId"],))
                conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                             "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                             (bid, res["BookingState"]))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", sid, f"cancelled reservation for book {bid}")
        return True, "Reservation cancelled."

    # ---------- queries ----------
    def get_user_history(self, student_id):
        """Return {'current': [...], 'returned': [...], 'reservations': [...]} or None on error."""
        sid = validator.clean(student_id)
        today = _today()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.LoanId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? ORDER BY ub.LoanId DESC",
                (sid,))
        except DatabaseError:
            return None
        current, returned, reservations = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                current.append(_annotate_loan(row, today))
            elif row["BookingState"] > 0:
                row["status"] = f"Reserved (queue {row['BookingState']})"
                reservations.append(row)
            else:
                row["status"] = "Returned"
                returned.append(row)
        return {"current": current, "returned": returned, "reservations": reservations}

    def get_book_circulation(self, book_id):
        """Return {'book', 'loans', 'reservations'} for a book, or None if it does not exist."""
        bid = validator.clean(book_id)
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                "NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,))
            if not rows:
                return None
            today = _today()
            loans = [_annotate_loan(r, today) for r in db_manager.execute_query(
                "SELECT StudentId, BorrowTime, BookingState FROM user_book "
                "WHERE BookId = ? AND BorrowState = 1 ORDER BY LoanId", (bid,))]
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState, BorrowTime FROM user_book "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState", (bid,))
        except DatabaseError:
            return None
        return {"book": rows[0], "loans": loans, "reservations": reservations}

    def get_overdue_loans(self):
        today = _today()
        rows = db_manager.execute_query(
            "SELECT ub.LoanId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        overdue = []
        for row in rows:
            _annotate_loan(row, today)
            if row["status"] == "Overdue":
                overdue.append(row)
        return overdue


borrow_service = BorrowService()
