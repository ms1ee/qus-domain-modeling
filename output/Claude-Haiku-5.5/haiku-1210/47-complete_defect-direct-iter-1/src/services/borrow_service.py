"""Circulation: borrowing, returning, reservations and personal history."""
from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from utils.dateutils import due_date_for, is_overdue, today_iso
from utils.database import DatabaseError, db_manager
from utils.logger import current_actor, log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."
# A reservation that has been notified (copy returned) and is waiting for pickup.
READY_CONDITION = "BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NULL"


def cancel_reservation_row(conn, row):
    """Remove a queued reservation inside an open transaction and shift the queue up."""
    db_manager.tx_update(conn, "DELETE FROM user_book WHERE id = ?", (row["id"],))
    db_manager.tx_update(
        conn,
        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ?",
        (row["BookId"],),
    )
    db_manager.tx_update(
        conn,
        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
        (row["BookId"], row["BookingState"]),
    )


def _annotate_loans(rows):
    for row in rows:
        due = due_date_for(row["BorrowTime"])
        row["DueDate"] = due.isoformat() if due else "-"
        row["Overdue"] = "YES" if is_overdue(row["BorrowTime"]) else "no"
    return rows


class BorrowService:
    """Circulation business rules. Permission checks are done by the menus."""

    @staticmethod
    def _normalize_ids(student_id, book_id):
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return None, None, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return None, None, err
        return sid, bid, ""

    @staticmethod
    def _count_active_loans(conn, sid):
        return db_manager.tx_query(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        )[0]["c"]

    def _user_and_book(self, conn, sid, bid):
        user = db_manager.tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
        if not user:
            return None, "User not found. Please check your student ID."
        book = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if not book:
            return None, "Book not found. Please check the book ID."
        return book[0], ""

    # ----- borrow / return -------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        sid, bid, err = self._normalize_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                return self._borrow_in_tx(conn, sid, bid)
        except DatabaseError:
            return False, DB_ERROR_MSG

    def _borrow_in_tx(self, conn, sid, bid):
        book, err = self._user_and_book(conn, sid, bid)
        if book is None:
            return False, err
        active = self._count_active_loans(conn, sid)
        if active >= MAX_BORROW_LIMIT:
            return False, (f"Borrowing limit reached: you already have {active} of "
                           f"{MAX_BORROW_LIMIT} books. Return one before borrowing again.")
        duplicate = db_manager.tx_query(
            conn,
            "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        )
        if duplicate:
            return False, "You have already borrowed this book. Return it before borrowing again."
        if int(book["NumCanBorrow"] or 0) <= 0:
            return False, (f"Insufficient stock: no copies of '{book['BookName']}' are available. "
                           f"You can reserve it instead.")
        changed = db_manager.tx_update(
            conn,
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND NumCanBorrow > 0",
            (bid,),
        )
        if changed != 1:
            return False, f"Insufficient stock: no copies of '{book['BookName']}' are available."
        # Consume a ready-for-pickup reservation held by this user for this book.
        db_manager.tx_update(
            conn,
            f"DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND {READY_CONDITION}",
            (sid, bid),
        )
        today = today_iso()
        db_manager.tx_update(
            conn,
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 1, 0)",
            (sid, bid, today),
        )
        due = due_date_for(today)
        remaining = int(book["NumCanBorrow"]) - 1
        log_operation("BORROW", sid, f"book {bid} borrowed")
        return True, (f"Borrow successful! '{book['BookName']}' (ID {bid}) borrowed on {today}, "
                      f"due {due.isoformat()} ({LOAN_PERIOD_DAYS} days). "
                      f"Remaining available copies: {remaining}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed copy and notify the next reservation. Returns (success, message)."""
        sid, bid, err = self._normalize_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                return self._return_in_tx(conn, sid, bid)
        except DatabaseError:
            return False, DB_ERROR_MSG

    def _return_in_tx(self, conn, sid, bid):
        loans = db_manager.tx_query(
            conn,
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY id LIMIT 1",
            (sid, bid),
        )
        if not loans:
            return False, "No active loan of this book was found under your account."
        today = today_iso()
        db_manager.tx_update(
            conn,
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
            (today, loans[0]["id"]),
        )
        db_manager.tx_update(
            conn,
            "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        book = db_manager.tx_query(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))[0]
        notified = self._process_reservation_queue(conn, bid)
        message = (f"Return successful! '{book['BookName']}' (ID {bid}) returned on {today}. "
                   f"Available copies: {book['NumCanBorrow']}.")
        if notified:
            message += (f" Reader {notified}, first in the reservation queue, has been notified; "
                        f"the book is ready for pickup.")
        log_operation("RETURN", sid, f"book {bid} returned")
        return True, message

    @staticmethod
    def _process_reservation_queue(conn, bid):
        """Notify the first reservation in line. Returns the notified student ID or None."""
        head_rows = db_manager.tx_query(
            conn,
            "SELECT * FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, id LIMIT 1",
            (bid,),
        )
        if not head_rows:
            return None
        head = head_rows[0]
        db_manager.tx_update(
            conn,
            "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
            (head["id"],),
        )
        db_manager.tx_update(
            conn,
            "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ?",
            (bid,),
        )
        db_manager.tx_update(
            conn,
            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
            (bid,),
        )
        return head["StudentId"]

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, err = self._normalize_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                book, err = self._user_and_book(conn, sid, bid)
                if book is None:
                    return False, err
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "This book is currently available. Please borrow it directly."
                existing = db_manager.tx_query(
                    conn,
                    "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND "
                    f"(BorrowState = 1 OR BookingState > 0 OR {READY_CONDITION})",
                    (sid, bid),
                )
                if existing:
                    return False, "You already have an active loan, reservation or pickup for this book."
                if int(book["NumBookinged"] or 0) >= int(book["NumStorage"] or 0):
                    return False, "The reservation queue is full for this book (maximum equals stock quantity)."
                queue_number = int(book["NumBookinged"] or 0) + 1
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today_iso(), queue_number),
                )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RESERVE", sid, f"book {bid} queue {queue_number}")
        return True, (f"Reservation successful for '{book['BookName']}' (ID {bid}). "
                      f"Your queue number is {queue_number}.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel the caller's queued reservation. Returns (success, message)."""
        sid, bid, err = self._normalize_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    return False, "No active reservation was found for this book under your account."
                cancel_reservation_row(conn, rows[0])
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RESERVE_CANCEL", sid, f"book {bid} reservation cancelled")
        return True, "Reservation cancelled. The queue has been updated."

    # ----- queries ---------------------------------------------------------
    def get_user_history(self, student_id):
        """Return the caller's records grouped as borrowed, reserved, ready and returned."""
        sid = "" if student_id is None else str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.id DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        result = {"borrowed": [], "reserved": [], "ready": [], "returned": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            elif row["ReturnTime"] is None:
                result["ready"].append(row)
            else:
                result["returned"].append(row)
        _annotate_loans(result["borrowed"])
        return result

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.id, ub.StudentId, ub.BookId, b.BookName AS BookName, ub.BorrowTime "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id"
            )
        except DatabaseError:
            return []
        return _annotate_loans(rows)

    def get_all_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, b.BookName AS BookName, ub.BookingState AS QueueNumber, "
                "ub.BorrowTime FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
