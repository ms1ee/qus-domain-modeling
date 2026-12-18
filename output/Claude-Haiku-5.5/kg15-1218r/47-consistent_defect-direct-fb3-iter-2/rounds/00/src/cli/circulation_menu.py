"""Circulation flows shared by regular users and administrators."""

from datetime import date

from cli.common import (
    BOOK_COLUMNS,
    ask,
    choose,
    confirm,
    pause,
    print_header,
    print_result,
    print_table,
    require_admin,
    safe_action,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service, due_date_for
from utils.validators import (
    validate_author,
    validate_book_id,
    validate_student_id,
    validate_text,
)

SEARCH_OPTIONS = [
    ("t", "Title (fuzzy match)"),
    ("a", "Author (exact match)"),
    ("c", "Category"),
    ("i", "Book ID (exact match)"),
    ("p", "Publisher"),
    ("l", "All books"),
]


def _may_act_for(student_id):
    """Regular users may only operate on their own student ID; administrators may act for anyone."""
    if auth_service.is_admin():
        return True
    own = auth_service.current_user_id()
    if student_id == own:
        return True
    print_result(False, "Regular users may only operate on their own student ID.")
    return False


def _ask_student_id():
    return ask("Student ID", validate_student_id)


def _ask_book_id():
    return ask("Book ID", validate_book_id)


@safe_action
def borrow_flow():
    print_header("BORROW A BOOK")
    sid = _ask_student_id()
    if not _may_act_for(sid):
        return
    bid = _ask_book_id()
    ok, msg = borrow_service.borrow_book(sid, bid)
    print_result(ok, msg)


@safe_action
def return_flow():
    print_header("RETURN A BOOK")
    sid = _ask_student_id()
    if not _may_act_for(sid):
        return
    bid = _ask_book_id()
    ok, msg = borrow_service.return_book(sid, bid)
    print_result(ok, msg)


@safe_action
def reserve_flow():
    print_header("RESERVE A BOOK")
    sid = _ask_student_id()
    if not _may_act_for(sid):
        return
    bid = _ask_book_id()
    ok, msg = borrow_service.reserve_book(sid, bid)
    print_result(ok, msg)


@safe_action
def cancel_reservation_flow():
    print_header("CANCEL A RESERVATION")
    sid = _ask_student_id()
    if not _may_act_for(sid):
        return
    bid = _ask_book_id()
    ok, msg = borrow_service.cancel_reservation(sid, bid)
    print_result(ok, msg)


@safe_action
def search_flow():
    print_header("SEARCH BOOKS")
    idx = choose("Search by", SEARCH_OPTIONS)
    if idx is None:
        return
    criteria = {}
    if idx == 0:
        criteria["title"] = ask("Title keyword", lambda v: validate_text(v, "Keyword", 30))
    elif idx == 1:
        criteria["author"] = ask("Author name", validate_author)
    elif idx == 2:
        criteria["category"] = ask("Category", lambda v: validate_text(v, "Category", 10))
    elif idx == 3:
        criteria["book_id"] = ask("Book ID", validate_book_id)
    elif idx == 4:
        criteria["publisher"] = ask("Publisher", lambda v: validate_text(v, "Publisher", 30))
    books = book_service.search_books(**criteria)
    print(f"  {len(books)} book(s) found.")
    print_table(books, BOOK_COLUMNS)


def _display(value):
    return "-" if value is None or value == "" else str(value)


@safe_action
def status_flow():
    print_header("BOOK STATUS")
    bid = _ask_book_id()
    status = borrow_service.get_book_status(bid)
    if status is None:
        print_result(False, "No book with that ID was found.")
        return
    book = status["book"]
    print(f"  Title          : {_display(book['BookName'])}")
    print(f"  Book ID        : {_display(book['BookId'])}")
    print(f"  Author         : {_display(book['Auth'])}")
    print(f"  Category       : {_display(book['Category'])}")
    print(f"  Publisher      : {_display(book['Publisher'])}")
    print(f"  Publish date   : {_display(book['PublishTime'])}")
    print(f"  Total stock    : {_display(book['NumStorage'])}")
    print(f"  Available      : {_display(book['NumCanBorrow'])}")
    print(f"  Reservations   : {_display(book['NumBookinged'])}")
    print(f"  Times returned : {status['returned_count']}")
    today = date.today()
    loans = []
    for loan in status["loans"]:
        due = due_date_for(loan["BorrowTime"])
        loans.append({
            "StudentId": loan["StudentId"],
            "BorrowTime": loan["BorrowTime"],
            "DueDate": due.isoformat(),
            "Status": "OVERDUE" if today > due else "Borrowed",
        })
    print("\n  Current loans:")
    print_table(loans, [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
                        ("DueDate", "Due"), ("Status", "Status")])
    print("\n  Reservation queue:")
    print_table(status["reservations"], [("QueuePosition", "Position"), ("StudentId", "Student ID")])


@safe_action
def history_flow():
    print_header("CIRCULATION HISTORY")
    sid = _ask_student_id()
    if not _may_act_for(sid):
        return
    history = borrow_service.get_user_history(sid)
    print("\n  Currently borrowed:")
    borrowed = []
    for row in history["borrowed"]:
        borrowed.append({**row, "OverdueText": "YES" if row["Overdue"] else "no"})
    print_table(borrowed, [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                           ("DueDate", "Due"), ("OverdueText", "Overdue")])
    print("\n  Reservations:")
    print_table(history["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                          ("QueuePosition", "Queue position")])
    print("\n  Returned history:")
    print_table(history["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                     ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])


@safe_action
def active_loans_flow():
    if not require_admin():
        return
    print_header("ACTIVE LOANS")
    loans = borrow_service.get_active_loans()
    today = date.today()
    rows = []
    for loan in loans:
        due = due_date_for(loan["BorrowTime"])
        rows.append({**loan, "DueDate": due.isoformat(), "Status": "OVERDUE" if today > due else "Borrowed"})
    print(f"  {len(rows)} active loan(s).")
    print_table(rows, [("StudentId", "Student ID"), ("BookId", "Book ID"), ("BookName", "Title"),
                       ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")])


def user_menu():
    """Regular user functions: borrow, return, reserve and query."""
    options = [
        ("b", "Borrow a book"),
        ("r", "Return a book"),
        ("v", "Reserve an out-of-stock book"),
        ("c", "Cancel a reservation"),
        ("s", "Search books"),
        ("t", "Book status"),
        ("m", "My circulation history"),
    ]
    actions = [borrow_flow, return_flow, reserve_flow, cancel_reservation_flow,
               search_flow, status_flow, history_flow]
    from cli.help_menu import show_help

    while True:
        name = (auth_service.current_user or {}).get("Name", "")
        idx = choose(f"USER MENU - {name}", options + [("h", "Help information")], back_label="Back")
        if idx is None:
            return
        if idx == len(options):
            show_help()
        else:
            actions[idx]()


def admin_circulation_menu():
    """Circulation management for administrators (can act for any student)."""
    if not require_admin():
        return
    options = [
        ("b", "Borrow on behalf of a user"),
        ("r", "Return a book"),
        ("v", "Reserve an out-of-stock book"),
        ("c", "Cancel a reservation"),
        ("l", "List all active loans"),
        ("s", "Search books"),
        ("t", "Book status"),
        ("m", "Circulation history of a user"),
    ]
    actions = [borrow_flow, return_flow, reserve_flow, cancel_reservation_flow,
               active_loans_flow, search_flow, status_flow, history_flow]
    while True:
        idx = choose("CIRCULATION MANAGEMENT", options)
        if idx is None:
            return
        actions[idx]()
