"""Regular user menu. Administrators can also reach these functions."""
from cli.console import ask_text, pause, print_banner, print_table, run_menu, show_result
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.query_service import query_service
from utils.validators import validator

BOOK_COLUMNS = [
    ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
    ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
    ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
]

USER_HELP = """
Regular user help
-----------------
Borrow a book   : enter the Book ID. You may hold at most 5 books at a time.
Return a book   : enter the Book ID of a book you currently hold.
Reserve a book  : only for books with no available copies; you join a queue.
Cancel a reserv.: removes your place in the reservation queue.
Search books    : leave fields empty to skip. Title is a partial match.
Book status     : shows stock, current loans and the reservation queue.
My history      : shows your current loans, reservations and past returns.
Shortcuts       : type the option number, 'h' for help, 'b' to go back/logout.
"""


def _student_or_fail(target=None):
    user = auth_service.current_user
    if user is None:
        show_result(False, "Authentication required: please log in first.")
        return None
    return target or user["StudentId"]


def _ask_book_id():
    return ask_text("Book ID", validator.validate_book_id)


def borrow_action(target=None):
    student_id = _student_or_fail(target)
    if student_id is None:
        return
    print_banner("Borrow a Book")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, msg)


def return_action(target=None):
    student_id = _student_or_fail(target)
    if student_id is None:
        return
    print_banner("Return a Book")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.return_book(student_id, book_id)
    show_result(ok, msg)


def reserve_action(target=None):
    student_id = _student_or_fail(target)
    if student_id is None:
        return
    print_banner("Reserve a Book")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.reserve_book(student_id, book_id)
    show_result(ok, msg)


def cancel_action(target=None):
    student_id = _student_or_fail(target)
    if student_id is None:
        return
    print_banner("Cancel a Reservation")
    book_id = _ask_book_id()
    if book_id is None:
        return
    ok, msg = borrow_service.cancel_reservation(student_id, book_id)
    show_result(ok, msg)


def search_action():
    print_banner("Search Books")
    print("Leave a field empty to skip it. Title search is fuzzy; other fields are exact matches.")
    title = ask_text("Title keyword", optional=True)
    if title is None:
        return
    author = ask_text("Author", validator.validate_author, optional=True)
    if author is None:
        return
    category = ask_text("Category", validator.validate_category, optional=True)
    if category is None:
        return
    publisher = ask_text("Publisher", validator.validate_publisher, optional=True)
    if publisher is None:
        return
    book_id = ask_text("Book ID", validator.validate_book_id, optional=True)
    if book_id is None:
        return
    results = book_service.search_books(
        title=title or None, author=author or None, category=category or None,
        publisher=publisher or None, book_id=book_id or None)
    print(f"\n{len(results)} book(s) matched.")
    print_table(results, BOOK_COLUMNS)
    pause()


def status_action():
    print_banner("Book Status")
    book_id = _ask_book_id()
    if book_id is None:
        return
    info = query_service.book_status(book_id)
    if info is None:
        show_result(False, "Book not found.")
        return
    book = info["book"]
    print(f"\nTitle      : {book['BookName']}")
    print(f"Book ID    : {book['BookId']}")
    print(f"Author     : {book['Auth']}")
    print(f"Category   : {book['Category'] or '-'}")
    print(f"Publisher  : {book['Publisher'] or '-'}")
    print(f"Published  : {book['PublishTime'] or '-'}")
    print(f"Stock      : {book['NumStorage']}")
    print(f"Available  : {book['NumCanBorrow']}")
    print(f"Reserved   : {book['NumBookinged']}")
    print(f"Returned   : {info['returned_count']} past return(s)")
    is_admin = auth_service.is_admin()
    print("\nCurrent loans:")
    loan_columns = [("StudentId", "Student ID"), ("BorrowTime", "Borrowed"), ("DueDate", "Due")]
    if is_admin:
        loan_columns.insert(1, ("Name", "Name"))
        print_table(info["loans"], loan_columns)
    else:
        print(f"{len(info['loans'])} copy(ies) currently on loan.")
    print("\nReservation queue:")
    if is_admin:
        print_table(info["reservations"], [("BookingState", "Queue #"), ("StudentId", "Student ID"),
                                           ("Name", "Name")])
    else:
        print(f"{len(info['reservations'])} reservation(s) pending.")
    pause()


def history_action(target=None):
    student_id = _student_or_fail(target)
    if student_id is None:
        return
    data = query_service.user_circulation(student_id)
    columns = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
               ("DueDate", "Due"), ("ReturnTime", "Returned"), ("Status", "Status")]
    print_banner(f"Circulation History - {student_id}")
    print("\n[Currently borrowed]")
    print_table(data["borrowed"], columns)
    print("\n[Reservations]")
    print_table(data["reserved"], columns)
    print("\n[Returned / past records]")
    print_table(data["returned"], columns)
    pause()


def run_user_menu(as_admin=False):
    """Show the regular user menu. Requires an authenticated session."""
    if not auth_service.is_logged_in():
        show_result(False, "Please log in first.")
        return
    options = [
        ("1", "Borrow a book", borrow_action),
        ("2", "Return a book", return_action),
        ("3", "Reserve a book", reserve_action),
        ("4", "Cancel a reservation", cancel_action),
        ("5", "Search books", search_action),
        ("6", "Book status", status_action),
        ("7", "My circulation history", history_action),
    ]
    run_menu(
        "Regular User Menu" if not as_admin else "Regular User Functions",
        options,
        help_text=USER_HELP,
        is_active=auth_service.is_logged_in,
        back_label="Logout" if not as_admin else "Back to administrator menu",
    )
