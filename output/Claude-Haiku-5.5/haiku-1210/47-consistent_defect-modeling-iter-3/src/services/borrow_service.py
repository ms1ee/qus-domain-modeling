"""Circulation: borrowing, returning, reservation queue and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR, MAX_COPIES_PER_BOOK
from models.circulation import CirculationRecord
from services.inventory_service import inventory_service
from utils.database import DatabaseOperationError, db_manager
from utils.logger import log_operation
from utils.validators import clean_text, validator


class BorrowService:
    # ----- helpers (call while holding db_manager.lock where needed) --------
    def _find_user(self, sid):
        rows = db_manager.execute_query("SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def _find_book(self, bid):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def _active_loan_count(self, sid) -> int:
        return int(db_manager.scalar(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)))

    def _active_copies(self, sid, bid) -> int:
        return int(db_manager.scalar(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid)))

    def _reservation_rows(self, sid, bid) -> list:
        return db_manager.execute_query(
            "SELECT Id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BookingState > 0 ORDER BY BookingState, Id",
            (sid, bid))

    def _pending_reservations(self, bid) -> int:
        return int(db_manager.scalar(
            "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)))

    def _prepare(self, student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return None, None, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return None, None, err
        return sid, bid, ""

    # ----- commands ----------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid, bid, err = self._prepare(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.lock:
                user = self._find_user(sid)
                if user is None:
                    return False, f"Student ID '{sid}' is not registered. Please register first."
                book = self._find_book(bid)
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                if book["NumCanBorrow"] <= 0:
                    return False, (f"'{title}' is out of stock (0 available). "
                                   "You can reserve it to join the waiting queue.")
                copies = self._active_copies(sid, bid)
                if copies >= MAX_COPIES_PER_BOOK:
                    return False, (f"'{title}' has already been borrowed by you ({copies} copies). "
                                   f"A user may hold at most {MAX_COPIES_PER_BOOK} copies of the same book.")
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                active = self._active_loan_count(sid)
                if active >= limit:
                    return False, (f"Borrowing limit reached: you currently hold {active} book(s) "
                                   f"and the limit is {limit}. Return a book before borrowing more.")
                today = date.today()
                due = today + timedelta(days=LOAN_DAYS)
                statements = [
                    ("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                     "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today.isoformat())),
                    ("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                     "WHERE BookId = ? AND NumCanBorrow > 0", (bid,)),
                ]
                own = [row["Id"] for row in self._reservation_rows(sid, bid)]
                if own:
                    statements.extend(inventory_service.release_reservations(bid, own))
                db_manager.execute_transaction(statements)
        except DatabaseOperationError:
            return False, "Borrowing failed because of a database error. No changes were made."
        log_operation("BOOK_BORROW", sid, f"Borrowed {bid} ({title})")
        return True, (f"Borrowing successful! '{title}' (ID: {bid}) borrowed on {today.isoformat()}. "
                      f"Please return it by {due.isoformat()}.")

    def return_book(self, student_id, book_id):
        sid, bid, err = self._prepare(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.lock:
                if self._find_user(sid) is None:
                    return False, f"Student ID '{sid}' is not registered."
                book = self._find_book(bid)
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                loans = db_manager.execute_query(
                    "SELECT Id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY Id LIMIT 1", (sid, bid))
                if not loans:
                    return False, f"No active loan of '{title}' (ID: {bid}) was found for student {sid}."
                today = date.today().isoformat()
                statements = [
                    ("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                     "WHERE Id = ?", (today, loans[0]["Id"])),
                    ("UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                     "WHERE BookId = ?", (bid,)),
                ]
                head = db_manager.execute_query(
                    "SELECT Id, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState, Id LIMIT 1", (bid,))
                notified = None
                if head:
                    statements.extend(inventory_service.release_reservations(bid, [head[0]["Id"]]))
                    notified = head[0]["StudentId"]
                db_manager.execute_transaction(statements)
        except DatabaseOperationError:
            return False, "Return failed because of a database error. No changes were made."
        log_operation("BOOK_RETURN", sid, f"Returned {bid} ({title})")
        message = f"Book returned successfully. '{title}' (ID: {bid}) return time: {today}."
        if notified:
            log_operation("RESERVATION_NOTIFY", notified, f"Reserved copy of {bid} is available")
            message += (f" Notice: student {notified} was first in the reservation queue and has been "
                        "notified (recorded in the operation log) that a copy is available.")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, err = self._prepare(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.lock:
                user = self._find_user(sid)
                if user is None:
                    return False, f"Student ID '{sid}' is not registered. Please register first."
                book = self._find_book(bid)
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    return False, (f"'{title}' has {book['NumCanBorrow']} copy(ies) available. "
                                   "Please borrow it directly instead of reserving.")
                if book["NumStorage"] <= 0:
                    return False, f"'{title}' has no copies in stock, so reservations are not possible."
                existing = self._reservation_rows(sid, bid)
                if existing:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"(queue number {existing[0]['BookingState']}).")
                pending = self._pending_reservations(bid)
                if pending >= book["NumStorage"]:
                    return False, f"The reservation queue for '{title}' is full ({pending} waiting)."
                position = pending + 1
                statements = [
                    ("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                     "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, date.today().isoformat(), position)),
                    ("UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                     "WHERE BookId = ?", (bid,)),
                ]
                db_manager.execute_transaction(statements)
        except DatabaseOperationError:
            return False, "Reservation failed because of a database error. No changes were made."
        log_operation("BOOK_RESERVE", sid, f"Reserved {bid} at queue position {position}")
        return True, (f"Reservation successful! You are number {position} in the queue for "
                      f"'{title}' (ID: {bid}).")

    # ----- queries -----------------------------------------------------------
    def _records(self, sql, params=()) -> list:
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseOperationError:
            return []
        return [CirculationRecord.from_row(r) for r in rows]

    def get_active_loans(self, student_id) -> list:
        sid = clean_text(student_id) or ""
        return self._records(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.Id", (sid,))

    def get_history(self, student_id) -> list:
        sid = clean_text(student_id) or ""
        return self._records(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 ORDER BY ub.Id DESC",
            (sid,))

    def get_reservations(self, student_id) -> list:
        sid = clean_text(student_id) or ""
        return self._records(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState", (sid,))

    def get_book_loans(self, book_id) -> list:
        bid = clean_text(book_id) or ""
        return self._records(
            "SELECT ub.*, b.BookName, u.Name AS StudentName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))

    def get_book_reservations(self, book_id) -> list:
        bid = clean_text(book_id) or ""
        return self._records(
            "SELECT ub.*, b.BookName, u.Name AS StudentName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (bid,))

    def get_overdue_loans(self) -> list:
        records = self._records(
            "SELECT ub.*, b.BookName, u.Name AS StudentName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [r for r in records if r.is_overdue()]

    def count_active_loans(self) -> int:
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM user_book WHERE BorrowState = 1"))
        except DatabaseOperationError:
            return 0

    def count_reservations(self) -> int:
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM user_book WHERE BookingState > 0"))
        except DatabaseOperationError:
            return 0


borrow_service = BorrowService()
