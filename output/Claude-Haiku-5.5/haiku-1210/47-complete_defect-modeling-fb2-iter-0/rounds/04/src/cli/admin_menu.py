"""Administrator main menu and circulation management."""

from cli.book_menu import run_book_management
from cli.console import Menu, MenuItem, pause, print_loans, print_reservations, print_title
from cli.system_menu import run_data_menu, run_stats_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import run_user_management
from services.auth_service import auth_service
from services.borrow_service import borrow_service


def _all_loans() -> None:
    print_title("All Active Loans")
    print_loans(borrow_service.get_all_active_loans())
    pause()


def _overdue_loans() -> None:
    print_title("Overdue Loans")
    print_loans(borrow_service.get_overdue_loans())
    pause()


def _reservation_queues() -> None:
    print_title("Reservation Queues")
    print_reservations(borrow_service.get_all_reservations())
    pause()


def _user_functions() -> None:
    run_user_menu(back_label="Back to administrator menu")


def _circulation_menu() -> None:
    if not auth_service.require_admin():
        print("  Access denied: administrator privileges are required.")
        return
    Menu(
        "Circulation Management",
        [
            MenuItem("a", "View all active loans", _all_loans),
            MenuItem("o", "View overdue loans", _overdue_loans),
            MenuItem("r", "View reservation queues", _reservation_queues),
        ],
        back_label="Back to administrator menu",
    ).run()


def run_admin_menu() -> None:
    user = auth_service.current_user
    if user is None or not user.admin:
        print("  Access denied: administrator privileges are required.")
        return
    Menu(
        f"Administrator Menu - {user.name} ({user.student_id})",
        [
            MenuItem("u", "User management", run_user_management),
            MenuItem("k", "Book management", run_book_management),
            MenuItem("c", "Circulation management", _circulation_menu),
            MenuItem("s", "System statistics and charts", run_stats_menu),
            MenuItem("d", "Data backup, recovery and import/export", run_data_menu),
            MenuItem("f", "Regular user functions", _user_functions),
        ],
        back_label="Logout and return to main menu",
    ).run()
