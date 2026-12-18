"""Regular user menu: borrow, return, reserve, search, personal records, and book status."""
from cli.console import (
    MenuItem, ask, ask_valid, pause, print_table, print_title, read_password,
    report, run_menu, show_error, show_info, show_success,
)
from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def borrow_action():
    book_id = ask_valid("Book ID to borrow ('/back' to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(auth_service.current_student_id(), book_id)
    report(ok, message)


def return_action():
    book_id = ask_valid("Book ID to return ('/back' to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.return_book(auth_service.current_student_id(), book_id)
    report(ok, message)


def reserve_action():
    book_id = ask_valid("Book ID to reserve ('/back' to cancel): ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(auth_service.current_student_id(), book_id)
    report(ok, message)


def cancel_reservation_action():
    book_id = ask_valid("Book ID of the reservation to cancel: ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(auth_service.current_student_id(), book_id)
    report(ok, message)


def search_books_interactive():
    print_title("Book Search")
    show_info("Leave a field empty to skip it. Filled fields are combined with AND.")
    criteria = {
        "title": ask("Title keyword (fuzzy match): "),
        "author": ask("Author (exact): "),
        "category": ask("Category (exact): "),
        "book_id": ask("Book ID (exact): "),
        "publisher": ask("Publisher (exact): "),
    }
    checks = {
        "title": validator.validate_book_name,
        "author": validator.validate_author,
        "category": validator.validate_category,
        "book_id": validator.validate_book_id,
        "publisher": validator.validate_publisher,
    }
    active = {key: value for key, value in criteria.items() if value}
    if not active:
        show_error("Please enter at least one search condition.")
        return None
    for key, value in active.items():
        ok, message = checks[key](value)
        if not ok:
            show_error(message)
            return None
    results = book_service.search_books(**criteria)
    print_table(results, [
        ("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
        ("Category", "Category"), ("Publisher", "Publisher"), ("PublishTime", "Published"),
        ("NumStorage", "Stock"), ("NumCanBorrow", "Available"), ("NumBookinged", "Reserved"),
    ])
    show_info(f"{len(results)} result(s) found.")
    pause()
    return None


def print_user_records(records):
    print("\n[Currently borrowed]")
    print_table(records["borrowing"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("DueDate", "Due date"), ("Overdue", "Overdue"),
    ])
    print("\n[Reservations]")
    print_table(records["reservations"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("QueuePosition", "Queue #"),
        ("ReservedOn", "Reserved on"),
    ])
    print("\n[Past borrowing history]")
    print_table(records["history"], [
        ("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
        ("ReturnTime", "Returned"),
    ])


def my_records_action():
    print_title("My Circulation Records")
    show_info(f"Loan period: {LOAN_PERIOD_DAYS} days. Borrow limit: {MAX_BORROW_LIMIT} books.")
    print_user_records(borrow_service.get_user_records(auth_service.current_student_id()))
    pause()
    return None


def show_book_status(show_borrowers=False):
    book_id = ask_valid("Book ID: ", validator.validate_book_id)
    info = borrow_service.get_book_status(book_id)
    if info is None:
        show_error("Book not found.")
        return None
    print_title(f"Book Status - {info['BookName']}")
    print(f"Book ID          : {info['BookId']}")
    print(f"Title            : {info['BookName']}")
    print(f"Author           : {info['Auth']}")
    print(f"Category         : {info['Category'] or '-'}")
    print(f"Publisher        : {info['Publisher'] or '-'}")
    print(f"Publish date     : {info['PublishTime'] or '-'}")
    print(f"Total stock      : {info['NumStorage']}")
    print(f"Available        : {info['NumCanBorrow']}")
    print(f"Reservations     : {info['NumBookinged']}")
    print(f"Current status   : {info['status']}")
    print(f"Total past loans : {info['total_loans']}")
    if show_borrowers:
        print("\nCurrent borrowers:")
        print_table(info["borrowers"], [
            ("StudentId", "Student ID"), ("BorrowTime", "Borrowed"),
            ("DueDate", "Due date"), ("Overdue", "Overdue"),
        ])
        print("\nReservation queue:")
        print_table(info["queue"], [("QueuePosition", "Queue #"), ("StudentId", "Student ID")])
    pause()
    return None


def book_status_action():
    return show_book_status(show_borrowers=False)


def change_password_action():
    sid = auth_service.current_student_id()
    while True:
        password = read_password("New password: ")
        ok, message = validator.validate_password(password)
        if not ok:
            show_error(message)
            continue
        if read_password("Confirm new password: ") != password:
            show_error("Passwords do not match. Please try again.")
            continue
        break
    ok, message = user_service.update_user(sid, password=password)
    report(ok, message)
    return None


def run_user_menu(nested=False):
    """Run the regular user menu. nested=True when opened from the administrator menu."""
    user = auth_service.current_user
    if user is None:
        show_error("Please log in first.")
        return None
    items = [
        MenuItem("Borrow a book", "b", borrow_action),
        MenuItem("Return a book", "r", return_action),
        MenuItem("Reserve an unavailable book", "v", reserve_action),
        MenuItem("Cancel a reservation", "c", cancel_reservation_action),
        MenuItem("Search books", "f", search_books_interactive),
        MenuItem("My circulation records", "m", my_records_action),
        MenuItem("Book status", "t", book_status_action),
        MenuItem("Change my password", "p", change_password_action),
    ]
    exit_label = "Back to administrator menu" if nested else "Back to main menu (logout)"
    run_menu(f"User Menu - {user['Name']} ({user['StudentId']})", items, exit_label=exit_label)
    return None
