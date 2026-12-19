"""Regular user functions: borrow, return, reserve, search, status and history."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.user_service import user_service
from ui.book_menu import book_status_flow, search_books_flow
from ui.console import ask_field, ask_secret, print_error, print_header, print_info, show_result
from ui.display import print_loans, print_reservations, print_returned
from ui.menu import Menu
from utils.validators import validator


def _require(feature):
    if not auth_service.has_permission(feature):
        print_error("Permission denied for this function.")
        return False
    return True


def _current_student_id():
    return auth_service.current_user.student_id


def register_user_flow():
    """Register a new regular user account (also reachable from the main menu)."""
    print_header("User Registration")
    sid = ask_field("Student ID (letters and digits)", validator.validate_student_id)
    name = ask_field("Name", validator.validate_name)
    while True:
        password = ask_secret("Password")
        if not password:
            print_error("Password cannot be empty.")
            continue
        confirm_password = ask_secret("Confirm password")
        if password != confirm_password:
            print_error("The two passwords do not match. Please try again.")
            continue
        break
    tel = ask_field("Contact (phone or e-mail)", validator.validate_tel, optional=True)
    ok, message = user_service.register_user(sid, name, password, tel or None)
    show_result(ok, message)
    return None


def borrow_flow():
    if not _require("borrow"):
        return None
    book_id = ask_field("Book ID", validator.validate_book_id)
    ok, message = borrow_service.borrow_book(_current_student_id(), book_id)
    show_result(ok, message)
    return None


def return_flow():
    if not _require("return"):
        return None
    book_id = ask_field("Book ID to return", validator.validate_book_id)
    ok, message = borrow_service.return_book(_current_student_id(), book_id)
    show_result(ok, message)
    return None


def reserve_flow():
    if not _require("reserve"):
        return None
    book_id = ask_field("Book ID to reserve", validator.validate_book_id)
    ok, message = borrow_service.reserve_book(_current_student_id(), book_id)
    show_result(ok, message)
    return None


def cancel_reservation_flow():
    if not _require("reserve"):
        return None
    book_id = ask_field("Book ID of the reservation to cancel", validator.validate_book_id)
    ok, message = borrow_service.cancel_reservation(_current_student_id(), book_id)
    show_result(ok, message)
    return None


def history_flow():
    if not _require("query"):
        return None
    data = borrow_service.get_user_history(_current_student_id())
    if data is None:
        print_error("Unable to load your circulation history right now.")
        return None
    print_header("My Circulation History")
    print_info("Currently borrowed:")
    print_loans(data["current"])
    print_info("Past records (returned):")
    print_returned(data["returned"])
    print_info("Reservations:")
    print_reservations(data["reservations"])
    return None


def run_user_menu(back_label="Back to previous menu"):
    if not auth_service.is_logged_in:
        print_error("Please log in first.")
        return None
    user = auth_service.current_user
    menu = Menu(f"User Menu - {user.name} ({user.student_id})", back_label=back_label)
    menu.add_item("Borrow a book", borrow_flow, "w")
    menu.add_item("Return a book", return_flow, "t")
    menu.add_item("Reserve an out-of-stock book", reserve_flow, "v")
    menu.add_item("Cancel a reservation", cancel_reservation_flow, "x")
    menu.add_item("Search books", search_books_flow, "s")
    menu.add_item("Book status and details", book_status_flow, "d")
    menu.add_item("My circulation history", history_flow, "m")
    return menu.run()
