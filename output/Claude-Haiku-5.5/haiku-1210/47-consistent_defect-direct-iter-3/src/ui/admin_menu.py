"""Administrator menu: user management, book management, circulation, statistics and data tools."""
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from ui.book_menu import run_book_management
from ui.console import ask, choose, press_enter, print_table, run_action
from ui.data_menu import run_data_menu
from ui.stats_menu import run_statistics
from ui.user_admin_menu import run_user_management
from ui.user_menu import run_user_menu
from utils.validators import validator

LOAN_COLUMNS = [("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
                ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date")]
QUEUE_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("QueuePosition", "Queue"),
                 ("StudentId", "Student ID"), ("Name", "Name")]


def _ensure_admin():
    if auth_service.is_admin():
        return True
    print("  Permission denied: administrator rights required.")
    return False


def _view_loans():
    print_table(borrow_service.list_active_loans(), LOAN_COLUMNS)
    press_enter()


def _view_overdue():
    print_table(borrow_service.list_overdue(), LOAN_COLUMNS)
    press_enter()


def _view_queues():
    print_table(borrow_service.list_reservation_queues(), QUEUE_COLUMNS)
    press_enter()


def _force_return():
    sid = ask("Student ID", validator.validate_student_id)
    if sid is None:
        return
    bid = ask("Book ID", validator.validate_book_id)
    if bid is None:
        return
    ok, msg = borrow_service.return_book(sid, bid)
    print(f"  {msg}")


def run_circulation_management():
    while True:
        choice = choose("CIRCULATION MANAGEMENT", [
            ("1", "a", "View active loans"),
            ("2", "o", "View overdue items"),
            ("3", "q", "View reservation queues"),
            ("4", "f", "Force return (staff return)"),
            ("0", "b", "Back to previous menu"),
        ])
        if choice == "0":
            return
        if not _ensure_admin():
            return
        actions = {"1": _view_loans, "2": _view_overdue, "3": _view_queues, "4": _force_return}
        run_action(actions[choice])


def run_admin_menu():
    while True:
        if not _ensure_admin():
            return
        name = auth_service.current_user["Name"]
        choice = choose(f"ADMINISTRATOR MENU - {name}", [
            ("1", "u", "User management"),
            ("2", "b", "Book management"),
            ("3", "c", "Circulation management"),
            ("4", "s", "System statistics"),
            ("5", "d", "Data import/export & backup"),
            ("6", "f", "Regular user functions"),
            ("0", "x", "Back (logout)"),
        ])
        if choice == "0":
            return
        if not _ensure_admin():
            return
        if choice == "1":
            run_action(run_user_management)
        elif choice == "2":
            run_action(run_book_management)
        elif choice == "3":
            run_action(run_circulation_management)
        elif choice == "4":
            run_action(run_statistics)
        elif choice == "5":
            run_action(run_data_menu)
        elif choice == "6":
            run_action(run_user_menu)
