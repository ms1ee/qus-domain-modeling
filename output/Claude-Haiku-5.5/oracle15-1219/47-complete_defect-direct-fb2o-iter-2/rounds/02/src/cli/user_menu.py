"""Regular user menu (also available to administrators through the admin menu)."""
from cli.ui import (
    BOOK_COLUMNS,
    RECORD_COLUMNS,
    MenuItem,
    ask_validated,
    error,
    info,
    login_required,
    print_header,
    print_table,
    run_menu,
    success,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

SEARCH_TYPES = {
    "1": ("title", "Title keyword (fuzzy match)"),
    "2": ("author", "Author name (exact match)"),
    "3": ("category", "Category (exact match)"),
    "4": ("book_id", "Book ID (exact match)"),
    "5": ("publisher", "Publisher (exact match)"),
}


def _report(ok, message):
    if ok:
        success(message)
    else:
        error(message)


def _current_student_id():
    return auth_service.current_user["StudentId"]


def print_records(records):
    """Print the borrowing, reservation and history sections of a record set."""
    print("\n-- Currently borrowed --")
    print_table(records["borrowing"], RECORD_COLUMNS)
    print("\n-- Reservation queue --")
    print_table(records["reservations"], RECORD_COLUMNS)
    print("\n-- Past records (returned) --")
    print_table(records["history"], RECORD_COLUMNS)


@login_required
def do_borrow():
    print_header("BORROW A BOOK")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    _report(ok, message)


@login_required
def do_return():
    print_header("RETURN A BOOK")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    _report(ok, message)


@login_required
def do_reserve():
    print_header("RESERVE A BOOK")
    info("Reservations are available only when all copies are on loan.")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    _report(ok, message)


@login_required
def do_cancel_reservation():
    print_header("CANCEL A RESERVATION")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
    _report(ok, message)


@login_required
def show_my_records():
    print_header("MY CIRCULATION HISTORY")
    print_records(borrow_service.get_user_records(_current_student_id()))


@login_required
def search_books_flow():
    print_header("BOOK SEARCH")
    for key, (_, label) in SEARCH_TYPES.items():
        print(f"  [{key}] {label}")
    choice = input("Choose a search type: ").strip()
    if choice not in SEARCH_TYPES:
        error("Invalid search type.")
        return None
    field, label = SEARCH_TYPES[choice]
    keyword = ask_validated(label, validator.validate_search_term)
    if keyword is None:
        return None
    rows = book_service.search_books(**{field: keyword})
    print_table(rows, BOOK_COLUMNS)


@login_required
def book_status_flow():
    print_header("BOOK STATUS")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if book_id is None:
        return None
    status = borrow_service.get_book_circulation_status(book_id)
    if status is None:
        error("Book not found.")
        return None
    book = status["book"]
    print(f"Title      : {book['BookName']}")
    print(f"Book ID    : {book['BookId']}")
    print(f"Author     : {book['Auth']}")
    print(f"Category   : {book['Category'] or '-'}")
    print(f"Publisher  : {book['Publisher'] or '-'}")
    print(f"Published  : {book['PublishTime'] or '-'}")
    print(f"Stock      : {book['NumStorage']}")
    print(f"Available  : {book['NumCanBorrow']}")
    print(f"Reserved   : {book['NumBookinged']}")
    print(f"Times lent : {status['times_borrowed']}")
    print("\n-- Current borrowers --")
    print_table(status["borrowers"], [("StudentId", "Student ID"), ("Name", "Name"), ("BorrowTime", "Borrowed")])
    print("\n-- Reservation queue --")
    print_table(status["queue"], [("QueueNo", "Queue"), ("StudentId", "Student ID"), ("Name", "Name")])


@login_required
def run_query_menu():
    items = [
        MenuItem("My borrowing and reservation history", "m", show_my_records),
        MenuItem("Search books (title, author, category, ID, publisher)", "s", search_books_flow),
        MenuItem("Book status and circulation details", "t", book_status_flow),
    ]
    return run_menu("QUERY MENU", items)


@login_required
def run_user_menu():
    items = [
        MenuItem("Borrow a book", "b", do_borrow),
        MenuItem("Return a book", "r", do_return),
        MenuItem("Reserve a book (join queue when out of stock)", "v", do_reserve),
        MenuItem("Cancel a reservation", "c", do_cancel_reservation),
        MenuItem("Query (history, search, book status)", "x", run_query_menu),
    ]
    session = auth_service.current_user
    title = f"USER MENU - {session['Name']} ({session['StudentId']})"
    return run_menu(title, items, back_label="Logout")
