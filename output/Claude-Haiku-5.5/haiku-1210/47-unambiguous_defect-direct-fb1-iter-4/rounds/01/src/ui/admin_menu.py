"""Administrator menu: user/book/circulation management, statistics, data and backup."""

from services.book_service import book_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from services.user_service import user_service  # noqa: F401  (kept for module consistency)
from ui.book_menu import run_book_management
from ui.console import (Menu, MenuItem, ask, ask_validated, confirm, pause,
                        print_heading, print_table)
from ui.data_menu import run_backup_menu, run_data_menu
from ui.user_admin_menu import run_user_management
from ui.user_menu import run_user_menu
from services.auth_service import auth_service
from utils.chart_generator import MATPLOTLIB_AVAILABLE, chart_generator
from utils.validators import validator
from config.settings import BUSINESS_RULES


def _circulation_active():
    loans = borrow_service.get_all_active_loans()
    print_heading("ACTIVE LOANS")
    print_table(loans, ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate", "Overdue"],
                ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due", "Overdue"])
    pause()


def _circulation_reservations():
    reservations = borrow_service.get_all_reservations()
    print_heading("RESERVATION QUEUE")
    print_table(reservations, ["BookId", "BookName", "QueuePosition", "StudentId", "Name"],
                ["Book ID", "Title", "Queue No.", "Student ID", "Name"])
    pause()


def _circulation_overdue():
    overdue = [loan for loan in borrow_service.get_all_active_loans() if loan.get("Overdue")]
    print_heading(f"OVERDUE LOANS (more than {BUSINESS_RULES['loan_period_days']} days)")
    print_table(overdue, ["StudentId", "Name", "BookId", "BookName", "BorrowTime", "DueDate"],
                ["Student ID", "Name", "Book ID", "Title", "Borrowed", "Due"])
    pause()


def _circulation_force_return():
    student_id = ask_validated("Student ID of the borrower", validator.validate_student_id)
    book_id = ask_validated("Book ID", validator.validate_book_id)
    if not confirm(f"Record return of book {book_id} for student {student_id}?"):
        print("  Cancelled.")
        pause()
        return
    _success, message = borrow_service.return_book(student_id, book_id)
    print(f"  {message}")
    pause()


def run_circulation_menu():
    menu = Menu("CIRCULATION MANAGEMENT", [
        MenuItem("View active loans", _circulation_active, "a"),
        MenuItem("View reservation queue", _circulation_reservations, "r"),
        MenuItem("View overdue loans", _circulation_overdue, "o"),
        MenuItem("Record return on behalf of user", _circulation_force_return, "f"),
    ])
    return menu.run()


def _stats_overview():
    overview = stats_service.get_overview()
    if overview is None:
        print("  Statistics are unavailable because of a database error.")
        pause()
        return
    print_heading("SYSTEM OVERVIEW")
    print(f"  Total books          : {overview['total_books']}")
    print(f"  Total copies in stock: {overview['total_copies']}")
    print(f"  Total users          : {overview['total_users']}")
    print(f"  Current loans        : {overview['active_loans']}")
    print(f"  Current reservations : {overview['reservations']}")
    print(f"  Overdue loans        : {overview['overdue_loans']}")
    pause()


def _stats_low_stock():
    rows = stats_service.get_low_stock_books()
    print_heading(f"LOW-STOCK BOOKS (fewer than {BUSINESS_RULES['low_stock_threshold']} copies)")
    print_table(rows, ["BookName", "NumStorage"], ["Title", "Current stock"])
    pause()


def _stats_frequency():
    rows = stats_service.get_circulation_frequency()
    print_heading("CIRCULATION FREQUENCY (most circulated first)")
    print_table(rows, ["BookId", "BookName", "Times"], ["Book ID", "Title", "Times circulated"])
    pause()


def _stats_charts():
    if not MATPLOTLIB_AVAILABLE:
        print("  Charts require the matplotlib package, which is not installed.")
        pause()
        return
    paths = chart_generator.generate_all()
    if not paths:
        print("  No charts were generated (no data or a file error). See logs/system.log.")
    for path in paths:
        print(f"  Chart saved: {path}")
    pause()


def run_statistics_menu():
    menu = Menu("SYSTEM STATISTICS", [
        MenuItem("System overview", _stats_overview, "o"),
        MenuItem("Low-stock books", _stats_low_stock, "l"),
        MenuItem("Circulation frequency ranking", _stats_frequency, "f"),
        MenuItem("Generate statistical charts (PNG)", _stats_charts, "c"),
    ])
    return menu.run()


def run_admin_menu():
    """Administrator main menu. Returns BACK (logout) or EXIT."""
    user = auth_service.current_user
    if not auth_service.is_admin():
        print("  Access denied: administrator privileges are required.")
        return None
    menu = Menu(f"ADMINISTRATOR MENU - {user['Name']} ({user['StudentId']})", [
        MenuItem("User management", run_user_management, "u"),
        MenuItem("Book management", run_book_management, "k"),
        MenuItem("Circulation management", run_circulation_menu, "c"),
        MenuItem("System statistics & charts", run_statistics_menu, "s"),
        MenuItem("Data import / export", run_data_menu, "d"),
        MenuItem("Backup & recovery", run_backup_menu, "p"),
        MenuItem("Regular user functions", lambda: run_user_menu(back_label="Back to admin menu"), "f"),
    ], back_label="Logout")
    return menu.run()
