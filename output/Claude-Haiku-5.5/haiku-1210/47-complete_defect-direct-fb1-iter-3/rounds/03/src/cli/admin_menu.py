"""Administrator menu: user, book, circulation, statistics, data and regular functions."""
from cli import data_menu, user_admin_menu, user_menu
from cli.book_menu import run as book_management
from cli.helpers import print_header, print_info, print_error, print_table, require_admin, run_menu
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import borrow_service
from services.query_service import query_service
from utils.database import DatabaseError  # noqa: F401
from utils.validators import validator
from cli.helpers import read_valid
from services.book_service import book_service
from utils.chart_generator import chart_generator

LOAN_COLUMNS = [("StudentId", "Student ID"), ("UserName", "Name"), ("BookId", "Book ID"),
                ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
                ("OverdueText", "Status")]


def show_active_loans():
    require_admin()
    print_table(borrow_service.list_all_active_loans(), LOAN_COLUMNS)


def show_overdue_loans():
    require_admin()
    print_table(borrow_service.list_overdue_loans(), LOAN_COLUMNS)


def show_queue():
    require_admin()
    book_id = read_valid("Book ID: ", validator.validate_book_id)
    if book_service.get_book_by_id(book_id) is None:
        print_error("Book not found.")
        return
    print_table(borrow_service.list_queue(book_id),
                [("StudentId", "Student ID"), ("UserName", "Name"),
                 ("Status", "Status"), ("BorrowTime", "Reserved on")])


def circulation_management():
    run_menu(
        "Circulation Management",
        [
            ("a", "View all active loans", show_active_loans),
            ("o", "View overdue loans", show_overdue_loans),
            ("v", "View reservation queue of a book", show_queue),
        ],
    )


def show_statistics():
    require_admin()
    counts = query_service.get_system_counts()
    print_header("System Statistics")
    print(f"  Total books        : {counts['total_books']}")
    print(f"  Total users        : {counts['total_users']}")
    print(f"  Total copies       : {counts['total_copies']}")
    print(f"  Copies available   : {counts['available_copies']}")
    print(f"  Current loans      : {counts['active_loans']}")
    print(f"  Queued reservations: {counts['reservations']}")
    print(f"  Ready reservations : {counts['ready_reservations']}")

    print_header(f"Books with insufficient stock (fewer than {LOW_STOCK_THRESHOLD} copies)")
    print_table(query_service.get_low_stock_books(),
                [("BookName", "Book title"), ("NumStorage", "Current stock")])

    print_header("Circulation frequency (most circulated first)")
    print_table(query_service.get_circulation_frequency(),
                [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations")])


def generate_charts():
    require_admin()
    saved = []

    frequency = [row for row in query_service.get_circulation_frequency() if row["Times"] > 0][:10]
    if frequency:
        path = chart_generator.generate_bar_chart(
            "Top circulated books", [r["BookName"] for r in frequency], [r["Times"] for r in frequency],
            "circulation_frequency", xlabel="Book", ylabel="Circulations")
        saved.append(path)
    else:
        print_info("No circulation data yet; the frequency chart was skipped.")

    categories = query_service.get_category_distribution()
    if categories:
        path = chart_generator.generate_pie_chart(
            "Books by category", [r["Category"] for r in categories], [r["Titles"] for r in categories],
            "category_distribution")
        saved.append(path)

    low = query_service.get_low_stock_books()
    if low:
        path = chart_generator.generate_bar_chart(
            f"Books with fewer than {LOW_STOCK_THRESHOLD} copies", [r["BookName"] for r in low],
            [r["NumStorage"] for r in low], "low_stock", xlabel="Book", ylabel="Copies")
        saved.append(path)
    else:
        print_info("No books with insufficient stock; the low-stock chart was skipped.")

    saved = [p for p in saved if p]
    if saved:
        for path in saved:
            print(f"[OK] Chart saved: {path}")
    else:
        print_error("No charts were generated.")


def statistics_menu():
    run_menu(
        "System Statistics",
        [
            ("s", "Show statistics summary", show_statistics),
            ("c", "Generate statistical charts (PNG)", generate_charts),
        ],
    )


def regular_user_functions():
    require_admin()
    user_menu.run()


def run():
    run_menu(
        "Administrator Menu",
        [
            ("u", "User management", user_admin_menu.run),
            ("k", "Book management", book_management),
            ("c", "Circulation management", circulation_management),
            ("s", "System statistics & charts", statistics_menu),
            ("d", "Data import/export & backup", data_menu.run),
            ("r", "Regular user functions", regular_user_functions),
        ],
    )
