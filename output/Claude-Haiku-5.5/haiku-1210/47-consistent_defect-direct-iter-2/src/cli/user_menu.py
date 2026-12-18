"""Regular user functions (borrow, return, reserve, query).

Administrators can also use these functions through their menu.
"""
from cli.book_menu import search_flow, status_flow
from cli.console import ask_valid, ask_yes_no, print_header, print_table, read_input, read_secret, run_menu
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from utils.validators import validator


def ask_student_id():
    """Ask for a student ID; pressing Enter reuses the logged-in user's ID."""
    current = auth_service.current_user
    prompt = f"Student ID (Enter for {current['StudentId']}): " if current else "Student ID: "
    while True:
        value = read_input(prompt)
        if not value and current:
            return current["StudentId"]
        ok, error = validator.validate_student_id(value)
        if ok:
            return value
        print(f"  ! {error} (type /cancel to abort)")


def _ask_new_password():
    while True:
        password = read_secret("Password (6-40 characters): ")
        ok, error = validator.validate_password(password)
        if not ok:
            print(f"  ! {error}")
            continue
        if read_secret("Confirm password: ") != password:
            print("  ! Passwords do not match. Try again.")
            continue
        return password


def register_new_account(allow_admin_choice=False):
    """Interactive registration. Returns True if the account was created."""
    print_header("User Registration")
    sid = ask_valid("Student ID (1-20 letters/digits): ", validator.validate_student_id)
    name = ask_valid("Name (1-20 characters): ", validator.validate_name)
    password = _ask_new_password()
    tel = ask_valid("Contact phone/e-mail (optional, Enter to skip): ", validator.validate_tel, required=False)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    print(f"  {message}")
    if ok and allow_admin_choice and ask_yes_no("  Grant administrator rights to this account?"):
        _, role_message = user_service.set_user_role(sid, True)
        print(f"  {role_message}")
    return ok


def _borrow_action():
    sid = ask_student_id()
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(sid, bid)
    print(f"  {message}")
    if not ok and "out of stock" in message.lower():
        print("  Tip: use 'Reserve an out-of-stock book' to join the waiting queue.")


def _return_action():
    sid = ask_student_id()
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.return_book(sid, bid)
    print(f"  {message}")


def _reserve_action():
    sid = ask_student_id()
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(sid, bid)
    print(f"  {message}")


def _cancel_action():
    sid = ask_student_id()
    bid = ask_valid("Book ID: ", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(sid, bid)
    print(f"  {message}")


def _history_action():
    sid = ask_student_id()
    data = borrow_service.get_user_circulation(sid)
    print_header(f"Circulation records for {sid}")
    print("  Currently borrowed:")
    print_table(data["borrowed"], [("BookId", "Book ID"), ("BookName", "Title"),
                                   ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Status", "Status")])
    print("\n  Reservation queue:")
    print_table(data["reservations"], [("BookId", "Book ID"), ("BookName", "Title"),
                                       ("QueueNumber", "Queue #"), ("RequestTime", "Requested")])
    print("\n  Returned (history):")
    print_table(data["history"], [("BookId", "Book ID"), ("BookName", "Title"),
                                  ("BorrowTime", "Borrowed"), ("ReturnTime", "Returned")])


def query_menu():
    run_menu("Query Menu", [
        ("1", "Search books (title / author / category / book ID / publisher)", search_flow),
        ("2", "Book status query", status_flow),
        ("3", "My circulation history", _history_action),
    ])


def user_menu():
    run_menu("Borrowing & Query Menu", [
        ("1", "Borrow a book", _borrow_action),
        ("2", "Return a book", _return_action),
        ("3", "Reserve an out-of-stock book", _reserve_action),
        ("4", "Cancel a reservation", _cancel_action),
        ("5", "Query (books, book status, history)", query_menu),
    ])
