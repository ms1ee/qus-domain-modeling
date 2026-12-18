"""Regular user menu. The same functions are reused by administrators for their own account
and for circulation management on behalf of other users."""
from cli.book_menu import book_status_flow, search_books_flow
from cli.console import MenuItem, ask_valid, print_error, print_info, print_result, print_table, print_title, run_menu
from config.settings import MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_student_id():
    return auth_service.current_user.student_id if auth_service.current_user else None


def borrow_flow(student_id):
    print_title("Borrow a Book")
    print_info("Type /cancel at any prompt to go back.")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.borrow_book(student_id, book_id)
    print_result(ok, message)


def return_flow(student_id):
    print_title("Return a Book")
    print_info("Type /cancel at any prompt to go back.")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)


def reserve_flow(student_id):
    print_title("Reserve a Book")
    print_info("Reservations are accepted for books that are currently out of stock.")
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.reserve_book(student_id, book_id)
    print_result(ok, message)


def records_flow(student_id):
    print_title(f"Circulation Records - {student_id}")
    records = borrow_service.get_user_records(student_id)
    borrowed = records["borrowed"]
    print(f"\n  Currently borrowed ({len(borrowed)}/{MAX_BORROW_LIMIT}):")
    print_table(
        ["Book ID", "Title", "Borrowed on", "Due date", "Status"],
        [[r["book_id"], r["book_name"], r["borrow_time"], r["due_date"], r["status"]] for r in borrowed],
    )
    print("\n  Reservations:")
    print_table(
        ["Book ID", "Title", "Queue #", "Reserved on"],
        [[r["book_id"], r["book_name"], r["queue_no"], r["borrow_time"]] for r in records["reservations"]],
    )
    print("\n  Borrowing history:")
    print_table(
        ["Book ID", "Title", "Borrowed on", "Returned on"],
        [[r["book_id"], r["book_name"], r["borrow_time"], r["return_time"]] for r in records["history"]],
    )


def show_user_menu():
    user = auth_service.current_user
    if user is None:
        print_error("You must be logged in.")
        return
    items = [
        MenuItem("1", "b", "Borrow a book", lambda: borrow_flow(_current_student_id())),
        MenuItem("2", "r", "Return a book", lambda: return_flow(_current_student_id())),
        MenuItem("3", "v", "Reserve an out-of-stock book", lambda: reserve_flow(_current_student_id())),
        MenuItem("4", "m", "My circulation records", lambda: records_flow(_current_student_id())),
        MenuItem("5", "s", "Search books", search_books_flow),
        MenuItem("6", "t", "Book status", book_status_flow),
    ]
    run_menu(f"User Menu - {user.name} ({user.student_id})", items, back_label="Logout")
