"""Regular user menu (also reachable by administrators)."""
from cli.book_views import book_status_interactive, search_books_interactive
from cli.common import ask, print_table, print_title, run_menu, BackToPrevious
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator


def _current_student():
    user = auth_service.current_user
    if user is None:
        raise BackToPrevious()
    return user.student_id


def _ask_book_id():
    return ask("Book ID: ", validator=validator.validate_book_id)


def borrow_action():
    sid = _current_student()
    bid = _ask_book_id()
    _, msg = borrow_service.borrow_book(sid, bid)
    print(msg)


def return_action():
    sid = _current_student()
    bid = _ask_book_id()
    _, msg = borrow_service.return_book(sid, bid)
    print(msg)


def reserve_action():
    sid = _current_student()
    bid = _ask_book_id()
    _, msg = borrow_service.reserve_book(sid, bid)
    print(msg)


def cancel_reservation_action():
    sid = _current_student()
    bid = _ask_book_id()
    _, msg = borrow_service.cancel_reservation(sid, bid)
    print(msg)


def show_records_for(student_id):
    records = borrow_service.get_user_records(student_id)
    print_title(f"CIRCULATION RECORDS - {student_id}")
    print("Currently borrowed:")
    print_table(["Book ID", "Title", "Borrowed", "Due date", "Status"],
                [[i["book_id"], i["title"], i["borrow_time"], i["due_date"],
                  "OVERDUE" if i["overdue"] else "On loan"] for i in records["borrowed"]])
    print("\nReservations:")
    print_table(["Book ID", "Title", "Requested", "Queue no."],
                [[i["book_id"], i["title"], i["borrow_time"], i["queue_position"]]
                 for i in records["reserved"]])
    print("\nReturned history:")
    print_table(["Book ID", "Title", "Borrowed", "Returned"],
                [[i["book_id"], i["title"], i["borrow_time"], i["return_time"]]
                 for i in records["returned"]])


def my_records_action():
    show_records_for(_current_student())


def _logout():
    raise BackToPrevious()


def run_user_menu():
    user = auth_service.current_user
    if user is None:
        raise BackToPrevious()
    options = [
        ("1", "o", "Borrow a book", borrow_action),
        ("2", "e", "Return a book", return_action),
        ("3", "v", "Reserve a book (queue when out of stock)", reserve_action),
        ("4", "n", "Cancel a reservation", cancel_reservation_action),
        ("5", "c", "My circulation records", my_records_action),
        ("6", "f", "Search books", search_books_interactive),
        ("7", "t", "Book status", book_status_interactive),
        ("0", "x", "Log out / return to previous menu", _logout),
    ]
    run_menu(f"USER MENU - {user.name}", options)
