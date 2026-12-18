"""Regular user functions: borrow, return, reserve, history, search and book status.

These functions are shared by the regular user menu and the administrator menu.
"""
from cli.common import (MenuOption, ask, print_header, print_table, run_menu,
                        show_result)
from services.auth_service import auth_service
from services.book_service import book_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator

BOOK_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("Auth", "Author"),
                ("Category", "Category"), ("Publisher", "Publisher"),
                ("NumStorage", "Stock"), ("NumCanBorrow", "Available"),
                ("NumBookinged", "Reserved")]
LOAN_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("BorrowTime", "Borrowed"),
                ("DueDate", "Due date"), ("Overdue", "Overdue")]
RESERVE_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"),
                   ("QueuePosition", "Queue #"), ("BorrowTime", "Requested")]
RETURNED_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"),
                    ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")]


def _student_id():
    return auth_service.current_user["StudentId"]


def display_books(rows):
    print_table(rows, BOOK_COLUMNS)


def borrow_action():
    print_header("BORROW BOOK")
    book_id = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.borrow_book(_student_id(), book_id)
    show_result(ok, msg)


def return_action():
    print_header("RETURN BOOK")
    history = borrow_service.get_user_history(_student_id())
    print("Currently borrowed:")
    print_table(history["borrowed"], LOAN_COLUMNS)
    book_id = ask("Book ID to return", validator.validate_book_id)
    ok, msg = borrow_service.return_book(_student_id(), book_id)
    show_result(ok, msg)


def reserve_action():
    print_header("RESERVE BOOK")
    print("Reservations are possible only when no free copy is available.")
    book_id = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(_student_id(), book_id)
    show_result(ok, msg)


def cancel_reservation_action():
    print_header("CANCEL RESERVATION")
    book_id = ask("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(_student_id(), book_id)
    show_result(ok, msg)


def history_action():
    history = borrow_service.get_user_history(_student_id())
    print_header("MY BORROWING HISTORY")
    print("\n[Currently borrowed]")
    print_table(history["borrowed"], LOAN_COLUMNS)
    print("\n[Reservations]")
    print_table(history["reserved"], RESERVE_COLUMNS)
    print("\n[Past records (returned)]")
    print_table(history["returned"], RETURNED_COLUMNS)


def search_action():
    print_header("SEARCH BOOKS")
    print("Leave a field empty to skip it. Filled fields are combined (AND).")
    title = ask("Title keyword (fuzzy)", validator.validate_book_title, allow_empty=True) or None
    author = ask("Author (exact)", validator.validate_author, allow_empty=True) or None
    category = ask("Category (exact)", validator.validate_category, allow_empty=True) or None
    book_id = ask("Book ID (exact)", validator.validate_book_id, allow_empty=True) or None
    publisher = ask("Publisher (exact)", validator.validate_publisher, allow_empty=True) or None
    rows = book_service.search_books(title=title, author=author, category=category,
                                     book_id=book_id, publisher=publisher)
    print(f"Found {len(rows)} book(s).")
    display_books(rows)


def status_action():
    print_header("BOOK STATUS")
    book_id = ask("Book ID", validator.validate_book_id)
    status = book_service.get_book_status(book_id)
    if status is None:
        show_result(False, "Book not found.")
        return
    book = status["book"]
    print(f"Title      : {book['BookName']}")
    print(f"Book ID    : {book['BookId']}")
    print(f"Author     : {book['Auth']}")
    print(f"Category   : {book['Category'] or '-'}")
    print(f"Publisher  : {book['Publisher'] or '-'}")
    print(f"Published  : {book['PublishTime'] or '-'}")
    print(f"Stock      : {book['NumStorage']}  Available: {book['NumCanBorrow']}  "
          f"On loan: {status['on_loan']}  Reserved: {book['NumBookinged']}")
    print("\n[Current borrowers]")
    print_table(status["loans"], [("StudentId", "Student ID"), ("Name", "Name"),
                                  ("BorrowTime", "Borrowed")])
    print("\n[Reservation queue]")
    print_table(status["reservations"], [("QueuePosition", "Queue #"),
                                         ("StudentId", "Student ID"), ("Name", "Name")])


def register_flow():
    """Interactive user registration (used by guests and administrators)."""
    print_header("USER REGISTRATION")
    student_id = ask("Student ID (letters/digits, max 30)", validator.validate_student_id)
    name = ask("Name (max 20 characters)", validator.validate_name)
    password = ask("Password (6-40 characters)", validator.validate_password, secret=True)
    repeat = ask("Confirm password", secret=True)
    if repeat != password:
        show_result(False, "The two passwords do not match.")
        return
    tel = ask("Contact phone/e-mail (optional)", validator.validate_tel, allow_empty=True)
    ok, msg = user_service.register_user(student_id, name, password, tel or None)
    show_result(ok, msg)


def build_user_options():
    """Menu options available to every logged-in user (regular users and administrators)."""
    return [
        MenuOption("1", "b", "Borrow book", borrow_action),
        MenuOption("2", "r", "Return book", return_action),
        MenuOption("3", "v", "Reserve book (queue)", reserve_action),
        MenuOption("4", "n", "Cancel reservation", cancel_reservation_action),
        MenuOption("5", "m", "My borrowing history", history_action),
        MenuOption("6", "f", "Search books", search_action),
        MenuOption("7", "s", "Book status query", status_action),
    ]


def logout_action():
    auth_service.logout()
    show_result(True, "You have been logged out.")
    return "back"


def run_user_menu():
    """Regular user main menu."""
    if not auth_service.is_logged_in():
        show_result(False, "Please log in first.")
        return
    options = build_user_options() + [MenuOption("8", "o", "Logout", logout_action)]
    run_menu(f"REGULAR USER MENU - {auth_service.current_user['Name']}", options)
