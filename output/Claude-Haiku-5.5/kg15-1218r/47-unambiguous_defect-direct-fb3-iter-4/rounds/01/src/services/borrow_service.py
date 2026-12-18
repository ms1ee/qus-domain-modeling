"""Circulation management: borrowing, returning, reserving and circulation queries."""

from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DB_ERROR_MESSAGE, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


class BorrowService:
    """Business rules for loans and reservations."""

    # ----- helpers -------------------------------------------------------------
    @staticmethod
    def _today():
        return date.today()

    @staticmethod
    def _due_date(borrow_time):
        try:
            return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
        except ValueError:
            return None

    def _annotate_loans(self, rows):
        today = self._today()
        for row in rows:
            due = self._due_date(row.get("BorrowTime"))
            row["DueDate"] = due.isoformat() if due else ""
            row["Overdue"] = "Yes" if due and today > due else "No"
        return rows

    @staticmethod
    def _normalize_ids(student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return None, None, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return None, None, message
        return sid, bid, ""

    @staticmethod
    def _clear_reservation_tx(conn, sid, bid, position):
        """Remove a user's reservation inside a transaction and shift the queue forward."""
        db_manager.tx_update(
            conn,
            "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
            (sid, bid),
        )
        db_manager.tx_update(
            conn,
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
            (bid, position),
        )
        db_manager.tx_update(
            conn,
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )

    # ----- borrowing -----------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book after identity, stock, duplicate and limit checks. Returns (bool, str)."""
        # Identity verification: a user must be logged in and may only borrow on their own account.
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before borrowing books."
        if str(student_id or "").strip() != str(current.get("StudentId", "")).strip():
            return False, "Identity verification failed: you can only borrow books for your own account."

        sid, bid, error = self._normalize_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                users = db_manager.tx_query(
                    conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, "Identity verification failed: this student ID is not registered."
                is_admin = int(users[0]["IsAdmin"] or 0) == 1

                books = db_manager.tx_query(
                    conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID '{bid}' does not exist."
                title = books[0]["BookName"]

                existing = db_manager.tx_query(
                    conn, "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid))
                record = existing[0] if existing else None
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "Duplicate borrow: you already have this book on loan. Return it first."

                active = db_manager.tx_query(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))
                limit = BORROW_LIMITS["admin"] if is_admin else BORROW_LIMITS["user"]
                if int(active[0]["cnt"]) >= limit:
                    return False, (f"Borrowing limit reached: you may hold at most {limit} books at a time. "
                                   "Return a book first.")

                if int(books[0]["NumCanBorrow"]) <= 0:
                    return False, (f"Insufficient stock: '{title}' has no copies available now. "
                                   "You may reserve it instead.")

                today = self._today().isoformat()
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if record is not None:
                    booking = int(record["BookingState"] or 0)
                    if booking > 0:
                        self._clear_reservation_tx(conn, sid, bid, booking)
                        record = None
                if record is not None:
                    db_manager.tx_update(
                        conn,
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    db_manager.tx_update(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE

        due = self._due_date(today)
        log_operation("BORROW", sid, f"book={bid} borrowed={today} due={due.isoformat()}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}). Borrowed on {today}; "
                      f"please return by {due.isoformat()}.")

    # ----- returning -----------------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return a borrowed book, restock it and notify the next reservation. Returns (bool, str)."""
        sid, bid, error = self._normalize_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                records = db_manager.tx_query(
                    conn, "SELECT BorrowState FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if not records or int(records[0]["BorrowState"] or 0) != 1:
                    return False, "No active loan was found for this book under your account."
                today = self._today().isoformat()
                db_manager.tx_update(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_reservations = db_manager.tx_query(
                    conn,
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState ASC LIMIT 1",
                    (bid,),
                )
                notice = ""
                if next_reservations:
                    nxt_sid = next_reservations[0]["StudentId"]
                    nxt_pos = int(next_reservations[0]["BookingState"])
                    self._clear_reservation_tx(conn, nxt_sid, bid, nxt_pos)
                    notice = (f" The first reservation (student {nxt_sid}, queue position {nxt_pos}) "
                              "has been notified and may now borrow this book.")
                    log_operation("RESERVATION_NOTIFY", nxt_sid, f"book={bid} available")
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("RETURN", sid, f"book={bid} returned={today}")
        return True, f"Return successful! Book ID {bid} returned on {today}.{notice}"

    # ----- reservations --------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock. Returns (bool, str)."""
        sid, bid, error = self._normalize_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                users = db_manager.tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, "Identity verification failed: this student ID is not registered."
                books = db_manager.tx_query(
                    conn, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,))
                if not books:
                    return False, f"Book ID '{bid}' does not exist."
                book = books[0]
                title = book["BookName"]
                existing = db_manager.tx_query(
                    conn, "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid))
                record = existing[0] if existing else None
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "You currently have this book on loan, so it cannot be reserved."
                if record is not None and int(record["BookingState"] or 0) > 0:
                    return False, (f"You already hold a reservation for '{title}' "
                                   f"(queue number {record['BookingState']}).")
                if int(book["NumCanBorrow"]) > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                if int(book["NumStorage"]) <= 0:
                    return False, f"'{title}' has no copies in stock, so reservations are not possible."
                if int(book["NumBookinged"]) >= int(book["NumStorage"]):
                    return False, "The reservation queue for this book is full (limited to the stock quantity)."

                queue_count = db_manager.tx_query(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,))
                position = int(queue_count[0]["cnt"]) + 1
                today = self._today().isoformat()
                if record is not None:
                    db_manager.tx_update(
                        conn,
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid),
                    )
                else:
                    db_manager.tx_update(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                db_manager.tx_update(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}' (ID: {bid}). Your queue number is {position}."

    # ----- queries -------------------------------------------------------------
    def get_user_records(self, student_id):
        """Return {'borrowed', 'reserved', 'returned'} lists for one user."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, b.Auth, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (sid,),
        )
        borrowed, reserved, returned = [], [], []
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                borrowed.append(row)
            elif int(row["BookingState"] or 0) > 0:
                row["QueueNumber"] = row["BookingState"]
                reserved.append(row)
            elif row["ReturnTime"]:
                returned.append(row)
        self._annotate_loans(borrowed)
        return {"borrowed": borrowed, "reserved": reserved, "returned": returned}

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        return self._annotate_loans(rows)

    def get_all_reservations(self):
        rows = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber, ub.StudentId, u.Name "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookId, ub.BookingState"
        )
        return rows

    def get_book_status(self, book_id):
        """Detailed book information with current loans and reservation queue, or None."""
        bid = str(book_id or "").strip()
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {
            "book": book,
            "borrowers": self._annotate_loans(borrowers),
            "reservations": reservations,
        }


borrow_service = BorrowService()
