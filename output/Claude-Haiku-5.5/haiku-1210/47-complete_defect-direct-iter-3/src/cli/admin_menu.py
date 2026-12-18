"""Administrator menu: user/book/circulation management, statistics, data tools and user functions."""
from cli.book_menu import run_book_menu
from cli.console import choose, pause, print_header, print_section, print_table, confirm, show_result
from cli.data_menu import run_data_menu
from cli.user_menu import run_user_menu
from cli.user_mgmt_menu import run_user_management_menu
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.borrow_service import borrow_service
from services.stats_service import stats_service
from utils.chart_generator import chart_generator

LOW_STOCK_COLUMNS = [("BookName", "Title"), ("BookId", "Book ID"), ("NumStorage", "Stock")]
CIRCULATION_COLUMNS = [("BookName", "Title"), ("BookId", "Book ID"), ("Frequency", "Times borrowed")]
ACTIVE_LOAN_COLUMNS = [
    ("StudentId", "Student ID"), ("UserName", "Name"), ("BookId", "Book ID"),
    ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due"), ("Overdue", "Overdue"),
]
QUEUE_COLUMNS = [("BookId", "Book ID"), ("BookName", "Title"), ("QueueNumber", "Queue No."),
                 ("StudentId", "Student ID")]


def run_admin_menu():
    while auth_service.require_admin():
        user = auth_service.current_user
        choice = choose(
            f"ADMINISTRATOR MENU - {user['Name']}",
            [
                ("u", "User management", "users"),
                ("k", "Book management", "books"),
                ("c", "Circulation management", "circulation"),
                ("s", "System statistics and charts", "stats"),
                ("d", "Data import/export and backup", "data"),
                ("m", "Regular user functions", "user_functions"),
                ("o", "Logout", "logout"),
            ],
            back_label="Logout",
        )
        if choice in (None, "logout"):
            auth_service.logout()
            print("You have been logged out.")
            return
        if not auth_service.require_admin():
            print("Administrator rights are required for this action.")
            return
        if choice == "users":
            run_user_management_menu()
        elif choice == "books":
            run_book_menu(is_admin=True)
        elif choice == "circulation":
            circulation_menu()
        elif choice == "stats":
            statistics_flow()
        elif choice == "data":
            run_data_menu()
        elif choice == "user_functions":
            run_user_menu()


def circulation_menu():
    while auth_service.require_admin():
        choice = choose(
            "CIRCULATION MANAGEMENT",
            [
                ("l", "All active loans", "loans"),
                ("o", "Overdue loans", "overdue"),
                ("v", "Reservation queues", "queues"),
            ],
        )
        if choice is None:
            return
        if choice == "loans":
            print_section("Active loans")
            print_table(borrow_service.get_active_loans(), ACTIVE_LOAN_COLUMNS)
            pause()
        elif choice == "overdue":
            print_section("Overdue loans")
            print_table(borrow_service.get_active_loans(overdue_only=True), ACTIVE_LOAN_COLUMNS)
            pause()
        elif choice == "queues":
            print_section("Reservation queues")
            print_table(borrow_service.get_reservation_queues(), QUEUE_COLUMNS)
            pause()


def statistics_flow():
    overview = stats_service.get_overview()
    print_header("SYSTEM STATISTICS")
    print(f"  Total books           : {overview['total_books']}")
    print(f"  Total users           : {overview['total_users']}")
    print(f"  Total stock (copies)  : {overview['total_stock']}")
    print(f"  Current loans         : {overview['active_loans']}")
    print(f"  Current reservations  : {overview['active_reservations']}")
    print_section(f"Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD})")
    print_table(overview["low_stock"], LOW_STOCK_COLUMNS)
    print_section("Circulation frequency (most borrowed first)")
    print_table(overview["circulation"], CIRCULATION_COLUMNS)
    if confirm("Generate statistical charts (PNG, saved to data/charts)?"):
        paths = chart_generator.generate_all_charts()
        if paths:
            for path in paths:
                print(f"  Chart saved: {path}")
            show_result(True, f"{len(paths)} chart(s) generated.")
        else:
            show_result(False, "No chart was generated (no data or matplotlib unavailable).")
    pause()
