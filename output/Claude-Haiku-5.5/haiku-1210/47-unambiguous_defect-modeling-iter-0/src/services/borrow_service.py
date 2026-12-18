"""Circulation service: borrowing, returning, reserving and circulation records."""
from datetime import date, timedelta

from config.settings import ADMIN_BORROW_LIMIT, LOAN_PERIOD_DAYS, USER_BORROW_LIMIT
from utils.database import BusinessRuleError, DatabaseError, db_manager, fetch_dicts
from utils.logger import log_error, log_operation


def _clean(value):
    return "" if value is None else str(value).strip()


class BorrowService:
    """Each user/book pair has one row in user_book (schema primary key).

    BorrowState 1 = currently on loan; BookingState > 0 = queue position.
    Books: NumStorage = total copies, NumCanBorrow = copies on the shelf,
    NumBookinged = number of reservations in the queue.
    """

    @staticmethod
    def get_borrow_limit(user):
        return ADMIN_BORROW_LIMIT if int(user.get("IsAdmin") or 0) == 1 else USER_BORROW_LIMIT

    @staticmethod
    def _load_user(conn, student_id):
        rows = fetch_dicts(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
        if not rows:
            raise BusinessRuleError("Identity verification failed: student ID not found.")
        return rows[0]

    @staticmethod
    def _load_book(conn, book_id):
        rows = fetch_dicts(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
        if not rows:
            raise BusinessRuleError(f"Book ID '{book_id}' does not exist.")
        return rows[0]

    @staticmethod
    def _load_record(conn, student_id, book_id):
        rows = fetch_dicts(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                           (student_id, book_id))
        return rows[0] if rows else None

    @staticmethod
    def _count_active_loans(conn, student_id):
        rows = fetch_dicts(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                                 "WHERE StudentId = ? AND BorrowState = 1", (student_id,))
        return int(rows[0]["cnt"]) if rows else 0

    @staticmethod
    def _renumber_queue(conn, book_id):
        rows = fetch_dicts(conn, "SELECT StudentId FROM user_book WHERE BookId = ? "
                                 "AND BookingState > 0 ORDER BY BookingState", (book_id,))
        for position, row in enumerate(rows, start=1):
            conn.execute("UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                         (position, row["StudentId"], book_id))

    def borrow_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                user = self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                record = self._load_record(conn, sid, bid)
                today = date.today()

                if record and int(record["BorrowState"] or 0) == 1:
                    due = (date.fromisoformat(record["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS))
                    raise BusinessRuleError(
                        f"Duplicate borrow: '{book['BookName']}' is already on loan to you "
                        f"(due {due.isoformat()})."
                    )

                limit = self.get_borrow_limit(user)
                if self._count_active_loans(conn, sid) >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books at a time."
                    )

                holds = int(record["BookingState"] or 0) if record else 0
                available = int(book["NumCanBorrow"] or 0)
                queued = int(book["NumBookinged"] or 0)
                if holds > 0:
                    if holds > available:
                        raise BusinessRuleError(
                            f"Your reservation is number {holds} in the queue, but only "
                            f"{available} copy(ies) are available now."
                        )
                else:
                    if available <= 0:
                        raise BusinessRuleError(
                            "Insufficient stock: no copies are available. You can reserve this book instead."
                        )
                    if available <= queued:
                        raise BusinessRuleError(
                            "All available copies are reserved for users in the queue. "
                            "Please reserve this book to join the queue."
                        )

                today_text = today.isoformat()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                        (today_text, sid, bid),
                    )
                    if holds > 0:
                        conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                                     (bid,))
                        self._renumber_queue(conn, bid)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today_text),
                    )
                conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1 WHERE BookId = ?", (bid,))
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except (DatabaseError, ValueError) as exc:
            log_error("borrow_book", str(exc))
            return False, "The borrow could not be completed due to a system error. Please try again."
        due_text = (today + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BORROW", sid, f"borrowed book {bid} '{title}'")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) was borrowed on {today_text}. "
                      f"Please return it by {due_text}.")

    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                record = self._load_record(conn, sid, bid)
                if not record or int(record["BorrowState"] or 0) != 1:
                    raise BusinessRuleError(f"You have not borrowed '{book['BookName']}'.")
                today = date.today()
                borrow_day = date.fromisoformat(record["BorrowTime"])
                days_out = (today - borrow_day).days
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0 "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage) WHERE BookId = ?",
                    (bid,),
                )
                next_rows = fetch_dicts(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                next_user = next_rows[0]["StudentId"] if next_rows else None
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except (DatabaseError, ValueError) as exc:
            log_error("return_book", str(exc))
            return False, "The return could not be completed due to a system error. Please try again."

        message = f"Return successful! '{title}' (ID: {bid}) was returned on {today.isoformat()}."
        if days_out > LOAN_PERIOD_DAYS:
            message += f" The book was {days_out - LOAN_PERIOD_DAYS} day(s) overdue."
        log_operation("RETURN", sid, f"returned book {bid} '{title}'")
        if next_user:
            message += f" Notice: user {next_user} is next in the reservation queue and has been notified."
            log_operation("NOTIFY", next_user, f"book {bid} '{title}' is available for your reservation")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                record = self._load_record(conn, sid, bid)
                title = book["BookName"]
                if record and int(record["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(f"You already have '{title}' on loan.")
                if record and int(record["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue at position {record['BookingState']}."
                    )
                total = int(book["NumStorage"] or 0)
                available = int(book["NumCanBorrow"] or 0)
                queued = int(book["NumBookinged"] or 0)
                if total <= 0:
                    raise BusinessRuleError("This book has no copies registered, so it cannot be reserved.")
                if available > queued:
                    raise BusinessRuleError(
                        f"{available} cop(y/ies) are available now. Please borrow the book directly."
                    )
                if queued >= total:
                    raise BusinessRuleError(
                        f"The reservation queue is full ({queued} reservation(s) for {total} copies)."
                    )
                position = queued + 1
                today_text = date.today().isoformat()
                if record:
                    # The schema allows one row per user/book, so an old return record is reused.
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ? WHERE StudentId = ? AND BookId = ?",
                        (today_text, position, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today_text, position),
                    )
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except (DatabaseError, ValueError) as exc:
            log_error("reserve_book", str(exc))
            return False, "The reservation could not be completed due to a system error. Please try again."
        log_operation("RESERVE", sid, f"reserved book {bid} '{title}' at queue {position}")
        return True, (f"Reservation successful! You are number {position} in the queue for "
                      f"'{title}' (ID: {bid}). Queue number: {position}.")

    # ----- circulation queries -------------------------------------------
    @staticmethod
    def _decorate(row, today):
        item = dict(row)
        borrow_state = int(row.get("BorrowState") or 0)
        booking = int(row.get("BookingState") or 0)
        due_text = ""
        if borrow_state == 1 and row.get("BorrowTime"):
            due_day = date.fromisoformat(row["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS)
            due_text = due_day.isoformat()
            status = "OVERDUE" if due_day < today else "BORROWED"
        elif booking > 0:
            status = f"RESERVED (queue {booking})"
        elif row.get("ReturnTime"):
            status = "RETURNED"
        else:
            status = "-"
        item["DueDate"] = due_text
        item["Status"] = status
        return item

    def _records_query(self, where_sql, params=()):
        sql = (
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName, b.Auth, u.Name AS UserName "
            "FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            f"WHERE {where_sql} ORDER BY ub.BorrowTime DESC, ub.BookingState, ub.BookId"
        )
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        today = date.today()
        return [self._decorate(row, today) for row in rows]

    def get_user_records(self, student_id):
        """Return current loans, reservations and past records of a user, categorized."""
        rows = self._records_query("ub.StudentId = ?", (_clean(student_id),))
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            if int(row.get("BorrowState") or 0) == 1:
                result["borrowed"].append(row)
            elif int(row.get("BookingState") or 0) > 0:
                result["reserved"].append(row)
            else:
                result["history"].append(row)
        return result

    def get_active_records(self):
        """All current loans and reservations across the library."""
        return self._records_query("ub.BorrowState = 1 OR ub.BookingState > 0")

    def get_book_records(self, book_id):
        """Circulation records of one book (loans, reservations and history)."""
        return self._records_query("ub.BookId = ?", (_clean(book_id),))


borrow_service = BorrowService()
