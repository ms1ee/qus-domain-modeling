"""Circulation service: borrowing, returning, reserving and loan queries."""
from config.settings import MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from utils.dates import due_date, is_overdue, today_str
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation
from utils.validators import validator, first_error

# A user may not hold the same book twice (PRD 4.1.2: "The same user cannot borrow the same book twice").
DUPLICATE_BORROW_LIMIT = 1


def _clean(value):
    return "" if value is None else str(value).strip()


def _annotate(rows):
    for row in rows:
        row["DueDate"] = due_date(row.get("BorrowTime"))
        row["Overdue"] = is_overdue(row.get("BorrowTime"))
    return rows


class BorrowService:
    # ----- transactional helpers ------------------------------------------
    def _get_user(self, conn, sid):
        rows = db_manager.tx_query(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def _get_book(self, conn, bid):
        rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def _count(self, conn, sql, params):
        rows = db_manager.tx_query(conn, sql, params)
        return int(rows[0]["cnt"]) if rows else 0

    def _renumber_queue(self, conn, bid):
        """Re-assign queue positions 1..n and resync the book's reservation count."""
        rows = db_manager.tx_query(
            conn,
            "SELECT RecordId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState, RecordId",
            (bid,),
        )
        for position, row in enumerate(rows, start=1):
            db_manager.tx_update(conn, "UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                                 (position, row["RecordId"]))
        db_manager.tx_update(conn, "UPDATE book SET NumBookinged = ? WHERE BookId = ?",
                             (len(rows), bid))

    # ----- public operations ----------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        # Identity verification
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, f"Authentication failed: {msg}"
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                user = self._get_user(conn, sid)
                if user is None:
                    return False, ("Authentication failed: student ID not found. "
                                   "Please register before borrowing.")
                book = self._get_book(conn, bid)
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                # Duplicate borrowing check
                held = self._count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1",
                    (sid, bid),
                )
                if held >= DUPLICATE_BORROW_LIMIT:
                    return False, (f"Duplicate borrowing blocked: '{title}' is already borrowed by the "
                                   f"current user ({held} copy). Book already borrowed by current user.")
                available = int(book["NumCanBorrow"] or 0)
                queued = int(book["NumBookinged"] or 0)
                own = db_manager.tx_query(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                # Inventory check
                if available <= 0:
                    return False, (f"Insufficient stock: '{title}' has no copies available. "
                                   "You can reserve it instead.")
                if not own and available <= queued:
                    return False, (f"Insufficient stock: all available copies of '{title}' are "
                                   "reserved for readers in the queue.")
                # Borrowing limit check
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                total = self._count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                if total >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books can be borrowed at a time."
                changed = db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                if changed == 0:
                    return False, f"Insufficient stock: '{title}' has no copies available."
                if own:
                    db_manager.tx_update(conn, "DELETE FROM user_book WHERE RecordId = ?",
                                         (own[0]["RecordId"],))
                    self._renumber_queue(conn, bid)
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, today_str()),
                )
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("book_borrow", sid, f"Borrowed '{bid}' ({title})")
        return True, f"Borrow successful! '{title}' (ID: {bid}). Please return it by {due_date(today_str())}."

    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        err = first_error([validator.validate_student_id(sid), validator.validate_book_id(bid)])
        if err:
            return False, err
        next_rows = []
        title = bid
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.tx_query(
                    conn,
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    return False, "No active loan of this book was found for this student ID."
                book = self._get_book(conn, bid)
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                db_manager.tx_update(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today_str(), loans[0]["RecordId"]),
                )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow < NumStorage",
                    (bid,),
                )
                next_rows = db_manager.tx_query(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("book_return", sid, f"Returned '{bid}' ({title})")
        message = f"Return successful! '{title}' (ID: {bid}) is back in stock."
        if next_rows:
            next_sid = next_rows[0]["StudentId"]
            message += f" Notification sent to the next reader in the queue: {next_sid}."
            log_operation("reservation_notify", next_sid, f"Book '{bid}' is available for pickup")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        err = first_error([validator.validate_student_id(sid), validator.validate_book_id(bid)])
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                if self._get_user(conn, sid) is None:
                    return False, "Student ID is not registered. Please register first."
                book = self._get_book(conn, bid)
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "The book is currently available. Please borrow it directly instead."
                existing = db_manager.tx_query(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {existing[0]['BookingState']}).")
                queued = int(book["NumBookinged"] or 0)
                if queued >= int(book["NumStorage"] or 0):
                    return False, "The reservation queue is full (reservations cannot exceed the stock)."
                position = queued + 1
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, today_str(), position),
                )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("book_reserve", sid, f"Reserved '{bid}' at queue position {position}")
        return True, f"Reservation successful! Your queue number for '{book['BookName']}' is {position}."

    def get_user_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'returned': [...]} or None on error."""
        sid = _clean(student_id)
        try:
            current = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime", (sid,))
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState, ub.BookId, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BorrowState = 0 "
                "AND ub.BookingState > 0 ORDER BY ub.BookingState", (sid,))
            returned = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BorrowState = 0 "
                "AND ub.BookingState = 0 ORDER BY ub.ReturnTime DESC, ub.RecordId DESC", (sid,))
        except DatabaseError:
            return None
        return {"current": _annotate(current), "reservations": reservations, "returned": returned}

    def list_active_loans(self, overdue_only=False):
        """Return all active loans across users, optionally only overdue ones."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime, ub.StudentId")
        except DatabaseError:
            return []
        rows = _annotate(rows)
        if overdue_only:
            rows = [row for row in rows if row["Overdue"]]
        return rows


borrow_service = BorrowService()
