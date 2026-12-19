"""Circulation service: borrowing, returning, reservation queue and circulation queries."""
import datetime
from datetime import timedelta

from config.settings import DUPLICATE_BORROW_LIMIT, LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DB_ERROR_MESSAGE, db_manager, db_safe
from utils.logger import log_operation
from utils.validators import validator

CIRCULATION_QUERY = (
    "SELECT ur.RecordId, ur.StudentId, ur.BookId, ur.BorrowTime, ur.ReturnTime, "
    "ur.BorrowState, ur.BookingState, b.BookName, u.Name AS StudentName "
    "FROM user_book ur "
    "LEFT JOIN book b ON b.BookId = ur.BookId "
    "LEFT JOIN user u ON u.StudentId = ur.StudentId"
)


def _db_failure():
    return (False, DB_ERROR_MESSAGE)


def _clean(value):
    return "" if value is None else str(value).strip()


def _today():
    return datetime.date.today().isoformat()


def _due_date(borrow_date):
    base = datetime.date.fromisoformat(str(borrow_date)[:10])
    return (base + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _annotate(row):
    """Add display fields (title, due date, overdue flag) to a circulation row."""
    item = dict(row)
    item["title"] = row.get("BookName") or "(unknown book)"
    item["student_name"] = row.get("StudentName") or ""
    borrow_date = str(row.get("BorrowTime") or "")
    is_loan = int(row.get("BorrowState") or 0) == 1
    item["due_date"] = _due_date(borrow_date) if (is_loan and borrow_date) else ""
    item["overdue"] = bool(is_loan and item["due_date"] and _today() > item["due_date"])
    return item


class BorrowService:
    """Borrowing, returning and reservation rules."""

    @db_safe(_db_failure)
    def borrow_book(self, student_id, book_id):
        # Identity verification (Section 4.1.2): an unauthenticated session cannot borrow.
        if auth_service.current_user is None:
            return False, "You must log in before borrowing books."

        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err

        with db_manager.transaction() as cur:
            cur.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
            user_row = cur.fetchone()
            if user_row is None:
                return False, f"Student ID '{sid}' is not registered."
            limit = MAX_BORROW_ADMIN if user_row["IsAdmin"] else MAX_BORROW_USER

            cur.execute("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
            book_row = cur.fetchone()
            if book_row is None:
                return False, f"Book ID '{bid}' does not exist."
            title = book_row["BookName"]

            if book_row["NumCanBorrow"] <= 0:
                return False, (f"Insufficient stock: '{title}' has no copies available. "
                               f"You can reserve it instead.")

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                (sid, bid),
            )
            same_book = cur.fetchone()["cnt"]
            if same_book >= DUPLICATE_BORROW_LIMIT:
                return False, (f"'{title}' has already been borrowed by the current user ({sid}). "
                               f"A user may not borrow the same book more than {DUPLICATE_BORROW_LIMIT} time(s).")

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,),
            )
            if cur.fetchone()["cnt"] >= limit:
                return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."

            borrow_date = _today()
            cur.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, borrow_date),
            )
            # Borrowing consumes one available copy; NumStorage stays the total owned copies.
            cur.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )

        due = _due_date(borrow_date)
        log_operation("BOOK_BORROW", sid, f"Borrowed book {bid} '{title}', due {due}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) borrowed by {sid}. "
                      f"Borrow date: {borrow_date}, due date: {due}.")

    @db_safe(_db_failure)
    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err

        with db_manager.transaction() as cur:
            cur.execute(
                "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                "ORDER BY RecordId LIMIT 1",
                (sid, bid),
            )
            record = cur.fetchone()
            if record is None:
                return False, f"No active loan of book '{bid}' was found for student '{sid}'."

            today = _today()
            cur.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE RecordId = ?",
                (today, record["RecordId"]),
            )
            cur.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            cur.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,))
            title_row = cur.fetchone()
            title = title_row["BookName"] if title_row else bid
            message = f"Return successful! '{title}' (ID: {bid}) returned by {sid} on {today}."

            # Reservation queue: the first waiting reader receives the returned copy automatically.
            cur.execute(
                "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState, RecordId LIMIT 1",
                (bid,),
            )
            nxt = cur.fetchone()
            if nxt is not None:
                cur.execute(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today, nxt["RecordId"]),
                )
                cur.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                )
                cur.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                message += f" Reservation queue: the copy was automatically loaned to {nxt['StudentId']}."
                log_operation("RESERVATION_FULFILLED", nxt["StudentId"], f"Reserved book {bid} loaned automatically")

        log_operation("BOOK_RETURN", sid, f"Returned book {bid}")
        return True, message

    @db_safe(_db_failure)
    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err

        with db_manager.transaction() as cur:
            cur.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if cur.fetchone() is None:
                return False, f"Student ID '{sid}' is not registered."
            cur.execute(
                "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                (bid,),
            )
            book_row = cur.fetchone()
            if book_row is None:
                return False, f"Book ID '{bid}' does not exist."
            title = book_row["BookName"]

            if book_row["NumCanBorrow"] > 0:
                return False, f"Copies of '{title}' are currently available. Please borrow it directly."
            if book_row["NumStorage"] <= 0:
                return False, f"'{title}' has no stock to reserve."
            if book_row["NumBookinged"] >= book_row["NumStorage"]:
                return False, (f"The reservation queue for '{title}' is full "
                               f"(maximum equals total stock of {book_row['NumStorage']}).")

            cur.execute(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (sid, bid),
            )
            if cur.fetchone()["cnt"] > 0:
                return False, f"You are already in the reservation queue for '{title}'."

            cur.execute(
                "SELECT COALESCE(MAX(BookingState), 0) AS pos FROM user_book WHERE BookId = ? AND BookingState > 0",
                (bid,),
            )
            position = cur.fetchone()["pos"] + 1
            cur.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, _today(), position),
            )
            cur.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )

        log_operation("BOOK_RESERVE", sid, f"Reserved book {bid} queue position {position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{title}'."

    @db_safe(lambda: {"borrowed": [], "reserved": [], "history": []})
    def get_user_records(self, student_id):
        sid = _clean(student_id)
        rows = db_manager.execute_query(
            CIRCULATION_QUERY + " WHERE ur.StudentId = ? ORDER BY ur.RecordId DESC",
            (sid,),
        )
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            item = _annotate(row)
            if int(row.get("BorrowState") or 0) == 1:
                result["borrowed"].append(item)
            elif int(row.get("BookingState") or 0) > 0:
                result["reserved"].append(item)
            else:
                result["history"].append(item)
        return result

    @db_safe(lambda: None)
    def get_book_status(self, book_id):
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        rows = db_manager.execute_query(
            CIRCULATION_QUERY + " WHERE ur.BookId = ? AND (ur.BorrowState = 1 OR ur.BookingState > 0) "
            "ORDER BY ur.BookingState, ur.RecordId",
            (book.book_id,),
        )
        items = [_annotate(r) for r in rows]
        return {
            "book": book,
            "loans": [i for i in items if int(i.get("BorrowState") or 0) == 1],
            "reservations": [i for i in items if int(i.get("BookingState") or 0) > 0],
        }

    @db_safe(lambda: [])
    def list_active_loans(self):
        rows = db_manager.execute_query(CIRCULATION_QUERY + " WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId")
        return [_annotate(r) for r in rows]

    @db_safe(lambda: [])
    def list_overdue_loans(self):
        return [item for item in self.list_active_loans() if item["overdue"]]

    @db_safe(lambda: [])
    def list_reservations(self):
        rows = db_manager.execute_query(
            CIRCULATION_QUERY + " WHERE ur.BookingState > 0 ORDER BY ur.BookId, ur.BookingState"
        )
        return [_annotate(r) for r in rows]


borrow_service = BorrowService()
