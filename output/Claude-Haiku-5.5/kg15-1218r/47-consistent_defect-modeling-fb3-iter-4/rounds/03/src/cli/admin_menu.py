"""Administrator menu: user management, book management, circulation, statistics and data."""
from cli.book_menu import run_book_menu
from cli.console import (MenuOption, admin_required, ask_valid, print_error, print_header,
                         print_info, print_result, run_menu)
from cli.data_menu import run_data_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import run_user_management_menu
from models.loan import Loan
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.statistics_service import statistics_service
from utils.chart_generator import chart_generator
from utils.validators import validator


def _print_loans(loans: list[Loan]) -> None:
    if not loans:
        print_info("No records.")
        return
    print(f"{'Student ID':<14}{'Book ID':<16}{'Title':<24}{'Borrowed':<12}{'Due':<12}{'Status':<10}")
    print("-" * 88)
    for loan in loans:
        due = loan.due_date()
        status = "OVERDUE" if loan.is_overdue() else "on loan"
        print(f"{loan.student_id[:13]:<14}{loan.book_id[:15]:<16}{(loan.book_title or '-')[:23]:<24}"
              f"{loan.borrow_time[:10]:<12}{str(due or '-'):<12}{status:<10}")


@admin_required
def show_active_loans() -> None:
    print_header("Active Loans")
    _print_loans(borrow_service.list_active_loans())


@admin_required
def show_reservations() -> None:
    print_header("Reservation Queues")
    loans = borrow_service.list_reservations()
    if not loans:
        print_info("No reservations.")
        return
    print(f"{'Book ID':<16}{'Queue':<8}{'Student ID':<14}{'Title':<30}")
    print("-" * 68)
    for loan in loans:
        print(f"{loan.book_id[:15]:<16}{loan.reservation_queue:<8}{loan.student_id[:13]:<14}"
              f"{(loan.book_title or '-')[:29]:<30}")


@admin_required
def process_return() -> None:
    print_header("Process a Return")
    student_id = ask_valid("Student ID", validator.validate_student_id)
    if student_id is None:
        return
    book_id = ask_valid("Book ID", validator.validate_book_id)
    if book_id is None:
        return
    ok, message = borrow_service.return_book(student_id, book_id)
    print_result(ok, message)


@admin_required
def show_overview() -> None:
    print_header("System Overview")
    overview = statistics_service.get_overview()
    if not overview:
        print_error("Statistics are unavailable right now.")
        return
    print(f"  Total book titles : {overview['total_books']}")
    print(f"  Total copies      : {overview['total_copies']}")
    print(f"  Total users       : {overview['total_users']}")
    print(f"  Current loans     : {overview['active_loans']}")
    print(f"  Reservations      : {overview['reservations']}")


@admin_required
def show_low_stock() -> None:
    print_header("Books With Insufficient Stock (fewer than 5 copies)")
    rows = statistics_service.low_stock_books()
    if not rows:
        print_info("No books with insufficient stock.")
        return
    for row in rows:
        print(f"  {row['title']} ({row['book_id']}): {row['stock']} copies")


@admin_required
def show_frequency() -> None:
    print_header("Circulation Frequency")
    rows = statistics_service.circulation_frequency()
    if not rows:
        print_info("No books in the catalogue.")
        return
    for row in rows:
        print(f"  {row['times']:>5}  {row['title']} ({row['book_id']})")


@admin_required
def generate_charts() -> None:
    print_header("Generate Statistical Charts")
    paths = statistics_service.generate_charts()
    if not paths:
        print_info("No data available to chart yet.")
    for path in paths:
        print_result(True, f"Chart saved: {path}")
    removed = chart_generator.cleanup_old_charts(max_age_days=30)
    if removed:
        print_info(f"Removed {removed} outdated chart file(s).")


def circulation_menu() -> None:
    options = [
        MenuOption("View active loans", show_active_loans, "a"),
        MenuOption("View reservation queues", show_reservations, "q1"),
        MenuOption("Process a book return", process_return, "r"),
    ]
    run_menu("Circulation Management", options)


def statistics_menu() -> None:
    options = [
        MenuOption("System overview", show_overview, "o"),
        MenuOption("Low-stock books", show_low_stock, "l"),
        MenuOption("Circulation frequency", show_frequency, "f"),
        MenuOption("Generate charts (PNG)", generate_charts, "c"),
    ]
    run_menu("System Statistics", options)


def run_admin_menu() -> None:
    user = auth_service.current_user
    if user is None or not user.is_admin:
        print_error("Administrator permission is required.")
        return
    options = [
        MenuOption("User management", run_user_management_menu, "m"),
        MenuOption("Book management", run_book_menu, "k"),
        MenuOption("Circulation management", circulation_menu, "c"),
        MenuOption("System statistics and charts", statistics_menu, "t"),
        MenuOption("Data import/export and backup", run_data_menu, "d"),
        MenuOption("Regular user functions", run_user_menu, "f"),
    ]
    run_menu(f"Administrator Menu - {user.name}", options, back_label="Logout")
