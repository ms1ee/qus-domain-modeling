"""Borrow, return, reservation and circulation management screens."""
from services.borrow_service import borrow_service
from ui.console import Menu, ask, pause, print_table, show_result
from ui.query_ui import history_flow  # noqa: F401  (re-exported for menus)
from utils.validators import validator


def borrow_flow(student_id):
    book_id = ask("Book ID to borrow", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.borrow_book(student_id, book_id)
    show_result(ok, message)
    pause()
    return None


def return_flow(student_id):
    book_id = ask("Book ID to return", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.return_book(student_id, book_id)
    show_result(ok, message)
    pause()
    return None


def reserve_flow(student_id):
    book_id = ask("Book ID to reserve", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.reserve_book(student_id, book_id)
    show_result(ok, message)
    pause()
    return None


def cancel_reservation_flow(student_id):
    book_id = ask("Book ID of the reservation to cancel", validator.validate_book_id)
    if book_id is None:
        return None
    ok, message = borrow_service.cancel_reservation(student_id, book_id)
    show_result(ok, message)
    pause()
    return None


def list_loans_flow(overdue_only=False):
    loans = borrow_service.list_active_loans()
    if overdue_only:
        loans = [loan for loan in loans if loan["overdue"]]
        print("\n----- Overdue loans -----")
    else:
        print("\n----- Active loans -----")
    print_table(
        ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Overdue"],
        [[l["student_id"], l["student_name"], l["book_id"], l["book_name"], l["borrow_time"],
          l["due_date"], "YES" if l["overdue"] else "no"] for l in loans],
    )
    pause()
    return None


def _ask_student():
    return ask("Student ID", validator.validate_student_id)


def admin_borrow_flow():
    student_id = _ask_student()
    if student_id is None:
        return None
    return borrow_flow(student_id)


def admin_return_flow():
    student_id = _ask_student()
    if student_id is None:
        return None
    return return_flow(student_id)


def build_circulation_menu():
    menu = Menu("Circulation Management")
    menu.add("1", "l", "List active loans", lambda: list_loans_flow(False))
    menu.add("2", "o", "List overdue loans", lambda: list_loans_flow(True))
    menu.add("3", "w", "Borrow book for a student", admin_borrow_flow)
    menu.add("4", "r", "Return book for a student", admin_return_flow)
    menu.add_back()
    return menu
