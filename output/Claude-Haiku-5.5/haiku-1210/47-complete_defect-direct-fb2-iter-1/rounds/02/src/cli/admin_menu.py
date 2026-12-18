"""Administrator main menu and circulation management."""
from cli import book_menu, data_menu, stats_menu, user_admin_menu, user_menu
from cli.console import (
    LOAN_COLUMNS,
    ask,
    format_loans,
    guarded,
    print_result,
    print_section,
    print_table,
    require_admin,
    show_menu,
)
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from utils.validators import validator

ADMIN_OPTIONS = [
    ("users", "u", "User management"),
    ("books", "b", "Book management"),
    ("circulation", "c", "Circulation management"),
    ("stats", "s", "System statistics and charts"),
    ("data", "d", "Data backup, recovery and import/export"),
    ("user_functions", "f", "Regular user functions"),
]

CIRC_OPTIONS = [
    ("loans", "l", "View all active loans"),
    ("overdue", "o", "View overdue loans"),
    ("queue", "r", "View reservation queues"),
    ("return", "t", "Process a return on behalf of a user"),
]


@guarded
def show_loans_action(only_overdue=False):
    loans = borrow_service.get_active_loans()
    if only_overdue:
        loans = [loan for loan in loans if loan["Overdue"]]
        print_section(f"Overdue loans ({len(loans)})")
    else:
        print_section(f"Active loans ({len(loans)})")
    print_table(format_loans(loans), LOAN_COLUMNS)


@guarded
def show_queue_action():
    reservations = borrow_service.get_all_reservations()
    print_section("Reservation queues")
    print_table(reservations, [
        ("BookId", "Book ID", 12),
        ("BookName", "Title", 22),
        ("QueueNumber", "Queue #", 8),
        ("StudentId", "Student ID", 12),
        ("Name", "Name", 10),
        ("RequestDate", "Requested", 11),
    ])


@guarded
def return_on_behalf_action():
    if not require_admin():
        return
    student_id = ask("Student ID", validator.validate_student_id)
    book_id = ask("Book ID", validator.validate_book_id)
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)


def run_circulation_menu(back_label="Back to administrator menu"):
    if not require_admin():
        return
    actions = {
        "loans": show_loans_action,
        "overdue": lambda: show_loans_action(only_overdue=True),
        "queue": show_queue_action,
        "return": return_on_behalf_action,
    }
    while True:
        choice = show_menu("CIRCULATION MANAGEMENT", CIRC_OPTIONS, back_label=back_label)
        if choice == "back":
            return
        action = actions.get(choice)
        if action is not None:
            action()


def run_admin_menu():
    """Administrator menu loop."""
    if not require_admin():
        return
    actions = {
        "users": user_admin_menu.run_user_management,
        "books": book_menu.run_book_management,
        "circulation": run_circulation_menu,
        "stats": stats_menu.run_statistics_menu,
        "data": data_menu.run_data_menu,
        "user_functions": lambda: user_menu.run_user_menu(back_label="Back to administrator menu"),
    }
    while True:
        if not auth_service.is_admin():
            return
        title = f"ADMINISTRATOR MENU - {auth_service.current_user['Name']}"
        choice = show_menu(title, ADMIN_OPTIONS, back_label="Logout")
        if choice == "back":
            return
        action = actions.get(choice)
        if action is not None:
            action()
