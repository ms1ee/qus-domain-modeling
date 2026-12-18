"""Regular user menu: borrow, return, reserve and query."""
from cli.book_menu import book_status_flow, search_books_menu
from cli.common import ask_validated, print_header, print_table, run_menu
from config.settings import LIBRARY_SETTINGS
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

LOAN_DAYS = LIBRARY_SETTINGS["loan_period_days"]


def _current_student_id():
    return auth_service.current_user.student_id


def borrow_flow():
    print_header("Borrow a Book")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    _, msg = (True, "")
    ok, msg = borrow_service.borrow_book(_current_student_id(), book_id)
    print(msg)


def return_flow():
    print_header("Return a Book")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.return_book(_current_student_id(), book_id)
    print(msg)


def reserve_flow():
    print_header("Reserve a Book")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.reserve_book(_current_student_id(), book_id)
    print(msg)


def cancel_reservation_flow():
    print_header("Cancel a Reservation")
    book_id = ask_validated("Book ID", validator.validate_book_id)
    ok, msg = borrow_service.cancel_reservation(_current_student_id(), book_id)
    print(msg)


def reserve_menu():
    run_menu("Reservations", [
        ("1", "v", "Reserve an out-of-stock book", reserve_flow),
        ("2", "c", "Cancel my reservation", cancel_reservation_flow),
    ])


def my_records_flow():
    records = borrow_service.get_user_records(_current_student_id())
    print_header("My Circulation Records")
    print("Currently borrowed:")
    borrowed_rows = []
    for rec in records["borrowed"]:
        status = "OVERDUE" if rec.is_overdue(LOAN_DAYS) else "On time"
        borrowed_rows.append([rec.book_id, rec.book_name, rec.borrow_time,
                              rec.due_date(LOAN_DAYS), status])
    print_table(["Book ID", "Title", "Borrowed", "Due date", "Status"], borrowed_rows)
    print("Reservation queue:")
    print_table(["Book ID", "Title", "Queue #", "Reserved on"],
                [[r.book_id, r.book_name, r.booking_state, r.borrow_time]
                 for r in records["reservations"]])
    print("History (returned):")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[r.book_id, r.book_name, r.borrow_time, r.return_time]
                 for r in records["history"]])


def query_menu():
    run_menu("Query", [
        ("1", "f", "Search books", search_books_menu),
        ("2", "m", "My circulation records", my_records_flow),
        ("3", "t", "Book status and circulation", book_status_flow),
    ])


def run_user_menu():
    """Regular user main menu (also used by administrators as 'regular user functions')."""
    user = auth_service.current_user
    run_menu(f"User Menu - {user.name} ({user.student_id})", [
        ("1", "b", "Borrow a book", borrow_flow),
        ("2", "r", "Return a book", return_flow),
        ("3", "v", "Reserve / cancel reservation", reserve_menu),
        ("4", "s", "Query books and records", query_menu),
    ])
