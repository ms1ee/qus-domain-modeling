"""Circulation service: borrowing, returning, reservations and loan records."""
from config.settings import BORROW_LIMITS
from utils.database import db_manager, DatabaseError
from utils.dates import due_date_str, is_overdue, today_str
from utils.logger import log_operation, log_system_event
from utils.validators import validator
from services.user_service import user_service


def _clean(value):
    return "" if value is None else str(value).strip()


def _find_record(tx, student_id, book_id):
    rows = tx.query(
        "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
    )
    return rows[0] if rows else None


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    def borrow_limit_for(self, user):
        return BORROW_LIMITS["admin"] if int(user.get("IsAdmin") or 0) == 1 else BORROW_LIMITS["user"]

    def _check_ids(self, student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        return validator.validate_book_id(book_id)

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Checks identity, stock, duplicates, limits and reservation queue."""
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = _clean(student_id), _clean(book_id)
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, "Identity verification failed: this student ID is not registered."
        limit = self.borrow_limit_for(user)
        try:
            success, message = self._borrow_in_transaction(sid, bid, limit)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        if success:
            log_operation("BORROW", sid, f"book_id={bid}")
        return success, message

    def _borrow_in_transaction(self, sid, bid, limit):
        today = today_str()
        with db_manager.transaction() as tx:
            books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not books:
                return False, "Book ID not found."
            book = books[0]
            title = book["BookName"]
            record = _find_record(tx, sid, bid)
            if record and int(record["BorrowState"] or 0) == 1:
                return False, "You have already borrowed this book. Return it before borrowing it again."
            active = tx.query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
            )[0]["c"]
            if active >= limit:
                return False, (f"Borrowing limit reached: at most {limit} books can be on loan at once. "
                               "Return a book before borrowing another.")
            queue_pos = int(record["BookingState"] or 0) if record else 0
            available = int(book["NumCanBorrow"] or 0)
            reserved = int(book["NumBookinged"] or 0)
            if available <= 0:
                return False, (f"Insufficient stock: '{title}' has no available copies. "
                               "You can reserve it to join the queue.")
            if queue_pos != 1 and available <= reserved:
                if queue_pos:
                    return False, (f"All available copies are held for the reservation queue. "
                                   f"Your queue position is {queue_pos}; please wait.")
                return False, ("All available copies are held for users in the reservation queue. "
                               "You can reserve this book to join the queue.")
            if queue_pos > 0:
                tx.update(
                    "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                    (bid, queue_pos),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
            if record is None:
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
            else:
                tx.update(
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
            tx.update(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
        return True, (f"Borrowed '{title}' successfully. Borrow date: {today}; "
                      f"due date: {due_date_str(today)} ({'30'} day loan period).")

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restoring availability and noting the next reservation."""
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = _clean(student_id), _clean(book_id)
        today = today_str()
        try:
            with db_manager.transaction() as tx:
                record = _find_record(tx, sid, bid)
                if record is None or int(record["BorrowState"] or 0) != 1:
                    return False, "No active loan found for this student ID and book ID."
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                head = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1", (bid,)
                )
                borrow_date = record["BorrowTime"]
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."

        title = books[0]["BookName"] if books else bid
        message = f"Returned '{title}' successfully on {today}."
        if is_overdue(borrow_date, today):
            message += " Note: this book was returned after its due date."
        if head:
            next_user = head[0]["StudentId"]
            message += f" Reservation queue: student {next_user} is next and has been notified."
            log_system_event("RESERVATION_NOTICE", f"book_id={bid} available; notify student {next_user}")
        log_operation("RETURN", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that has no free copies."""
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = _clean(student_id), _clean(book_id)
        if user_service.get_user_by_id(sid) is None:
            return False, "Identity verification failed: this student ID is not registered."
        today = today_str()
        try:
            with db_manager.transaction() as tx:
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, "Book ID not found."
                book = books[0]
                title = book["BookName"]
                record = _find_record(tx, sid, bid)
                if record and int(record["BorrowState"] or 0) == 1:
                    return False, "You currently have this book on loan; there is no need to reserve it."
                if record and int(record["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue for '{title}' at position "
                                   f"{int(record['BookingState'])}.")
                available = int(book["NumCanBorrow"] or 0)
                reserved = int(book["NumBookinged"] or 0)
                storage = int(book["NumStorage"] or 0)
                if available - reserved > 0:
                    return False, ("Copies are currently available. Please borrow the book directly "
                                   "instead of reserving it.")
                if reserved >= storage:
                    return False, ("The reservation queue is full: reservations cannot exceed the "
                                   "stock quantity.")
                position = reserved + 1
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if record is None:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                else:
                    tx.update(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("RESERVE", sid, f"book_id={bid}, queue_no={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Remove a student from the reservation queue and shift later positions up."""
        ok, message = self._check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = _clean(student_id), _clean(book_id)
        try:
            with db_manager.transaction() as tx:
                record = _find_record(tx, sid, bid)
                if record is None or int(record["BookingState"] or 0) <= 0:
                    return False, "You do not have a reservation for this book."
                position = int(record["BookingState"])
                tx.update(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                )
                tx.update(
                    "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                    (bid, position),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book_id={bid}")
        return True, "Reservation cancelled. The queue has been updated."

    def get_user_records(self, student_id):
        """Return a student's records grouped as borrowed, reserved and history."""
        result = {"borrowed": [], "reserved": [], "history": []}
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            (_clean(student_id),),
        )
        for row in rows:
            item = dict(row)
            queue = int(row["BookingState"] or 0)
            if int(row["BorrowState"] or 0) == 1:
                item["DueDate"] = due_date_str(row["BorrowTime"])
                item["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"]) else "On loan"
                result["borrowed"].append(item)
            elif queue > 0:
                item["DueDate"] = None
                item["Status"] = f"Queue position {queue}"
                result["reserved"].append(item)
            elif row["ReturnTime"]:
                item["DueDate"] = due_date_str(row["BorrowTime"])
                item["Status"] = "Returned"
                result["history"].append(item)
        return result

    def get_all_active_loans(self):
        """Return every current loan with due dates and overdue status."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        for item in rows:
            item["DueDate"] = due_date_str(item["BorrowTime"])
            item["Status"] = "OVERDUE" if is_overdue(item["BorrowTime"]) else "On loan"
        return rows


borrow_service = BorrowService()
