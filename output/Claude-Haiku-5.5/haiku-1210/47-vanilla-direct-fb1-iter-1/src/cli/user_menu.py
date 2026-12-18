"""Regular user menu. Administrators can also open it from the admin menu."""
from cli.common import (
    BOOK_COLUMNS,
    CIRCULATION_COLUMNS,
    HISTORY_COLUMNS,
    LOAN_COLUMNS,
    RESERVE_COLUMNS,
    Menu,
    ask_new_password,
    ask_secret,
    ask_valid,
    collect_fields,
    pause,
    print_header,
    print_table,
    report,
    require_login,
    text_or_dash,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from utils.validators import validator

BOOK_DETAIL_FIELDS = [
    ("Title", "BookName"),
    ("Book ID", "BookId"),
    ("Author", "Auth"),
    ("Category", "Category"),
    ("Publisher", "Publisher"),
    ("Publish date", "PublishTime"),
    ("Stock", "NumStorage"),
    ("Available", "NumCanBorrow"),
    ("Reserved", "NumBookinged"),
]


def _current_id():
    return auth_service.current_user["StudentId"]


def print_book_details(book):
    for label, key in BOOK_DETAIL_FIELDS:
        print(f"  {label:<12}: {text_or_dash(book.get(key))}")


def borrow_flow():
    print_header("BORROW A BOOK")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print("  Operation cancelled.")
        return
    ok, message = borrow_service.borrow_book(_current_id(), book_id)
    report(ok, message)


def return_flow():
    print_header("RETURN A BOOK")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print("  Operation cancelled.")
        return
    ok, message = borrow_service.return_book(_current_id(), book_id)
    report(ok, message)


def reserve_flow():
    print_header("RESERVE A BOOK (JOIN QUEUE)")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print("  Operation cancelled.")
        return
    ok, message = borrow_service.reserve_book(_current_id(), book_id)
    report(ok, message)


def cancel_reservation_flow():
    print_header("CANCEL RESERVATION")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print("  Operation cancelled.")
        return
    ok, message = borrow_service.cancel_reservation(_current_id(), book_id)
    report(ok, message)


def search_flow():
    print_header("SEARCH BOOKS")
    print("  Leave a field empty to skip it. Filled fields are combined (AND).")
    values = collect_fields([
        ("title", "Title keyword (fuzzy match)", validator.validate_book_name, True),
        ("author", "Author (exact match)", validator.validate_author, True),
        ("category", "Category (exact match)", validator.validate_category, True),
        ("publisher", "Publisher (exact match)", validator.validate_publisher, True),
        ("book_id", "Book ID (exact match)", validator.validate_book_id, True),
    ])
    if values is None:
        print("  Search cancelled.")
        return
    results = book_service.search_books(
        title=values["title"] or None,
        author=values["author"] or None,
        category=values["category"] or None,
        publisher=values["publisher"] or None,
        book_id=values["book_id"] or None,
    )
    print_table(results, BOOK_COLUMNS)


def show_records(student_id):
    """Print current loans, reservations and returned history for a user."""
    records = borrow_service.get_user_records(student_id)
    if records is None:
        report(False, "Could not load circulation records.")
        return
    print("\n  Currently borrowed:")
    print_table(records["current"], LOAN_COLUMNS)
    print("\n  Reservation queue:")
    print_table([dict(row, Queue=row["BookingState"]) for row in records["reservations"]], RESERVE_COLUMNS)
    print("\n  Returned history:")
    print_table(records["history"], HISTORY_COLUMNS)


def history_flow():
    print_header("MY CIRCULATION HISTORY")
    show_records(_current_id())
    pause()


def show_book_status(book_id):
    status = book_service.get_book_status(book_id)
    if status is None:
        report(False, f"No book with ID '{book_id}' was found.")
        return
    print_book_details(status["book"])
    rows = []
    for record in status["records"]:
        if record["BorrowState"] == 1:
            state = "Borrowed"
        elif record["BookingState"] > 0:
            state = f"Queue #{record['BookingState']}"
        else:
            state = "Returned"
        rows.append(dict(record, State=state))
    print("\n  Circulation records:")
    print_table(rows, CIRCULATION_COLUMNS)


def status_flow():
    print_header("BOOK STATUS")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        print("  Operation cancelled.")
        return
    show_book_status(book_id)
    pause()


def change_password_flow():
    print_header("CHANGE PASSWORD")
    old_password = ask_secret("Current password")
    new_password = ask_new_password()
    ok, message = auth_service.change_password(old_password, new_password)
    report(ok, message)


@require_login
def run_user_menu(exit_label="Back"):
    user = auth_service.current_user
    menu = Menu(
        f"USER MENU - {user['Name']} ({user['StudentId']})",
        [
            ("1", "b", "Borrow book", borrow_flow),
            ("2", "r", "Return book", return_flow),
            ("3", "v", "Reserve book (join queue)", reserve_flow),
            ("4", "c", "Cancel reservation", cancel_reservation_flow),
            ("5", "q", "Search books", search_flow),
            ("6", "s", "My circulation history", history_flow),
            ("7", "d", "Book status details", status_flow),
            ("8", "p", "Change password", change_password_flow),
        ],
        exit_label=exit_label,
    )
    menu.run()
