"""Administrator main menu: users, books, circulation, statistics, data, logs."""

from services.query_service import query_service
from ui.book_menu import build_book_menu
from ui.console import Menu, MenuItem, print_table, print_title, require_admin
from ui.data_menu import build_data_menu
from ui.user_admin_menu import build_user_admin_menu
from ui.user_menu import build_user_menu
from utils.logger import read_recent_logs


def circulation_flow():
    if not require_admin():
        return None
    loans = query_service.get_all_active_loans()
    columns = [
        ("StudentId", "Student ID"), ("Name", "Name"), ("BookId", "Book ID"),
        ("BookName", "Title"), ("BorrowTime", "Borrowed"), ("DueDate", "Due date"),
        ("Overdue", "Overdue"),
    ]
    print_title(f"Active loans ({len(loans)})")
    print_table(loans, columns)
    overdue = [row for row in loans if row["Overdue"] == "Yes"]
    print_title(f"Overdue loans ({len(overdue)})")
    print_table(overdue, columns)
    return None


def statistics_flow():
    if not require_admin():
        return None
    stats = query_service.get_system_statistics()
    print_title("System statistics")
    print(f"  Total books         : {stats['total_books']}")
    print(f"  Total users         : {stats['total_users']}")
    print(f"  Current loans       : {stats['active_loans']}")
    print(f"  Current reservations: {stats['active_reservations']}")
    print(f"  Overdue loans       : {stats['overdue_loans']}")
    print_title("Books with insufficient stock (fewer than 3 copies)")
    print_table(
        [{"BookId": r["BookId"], "BookName": r["BookName"], "Stock": r["NumStorage"]}
         for r in stats["low_stock"]],
        [("BookId", "Book ID"), ("BookName", "Title"), ("Stock", "Stock")],
    )
    print_title("Circulation frequency (highest first)")
    print_table(stats["circulation"], [("BookId", "Book ID"), ("BookName", "Title"), ("Times", "Circulations")])
    return None


def logs_flow():
    if not require_admin():
        return None
    print_title("Recent system log entries")
    lines = read_recent_logs(30)
    if lines is None:
        print("Could not read the log file (permission or I/O error).")
    elif not lines:
        print("No log entries yet.")
    else:
        for line in lines:
            print(line)
    return None


def build_admin_menu() -> Menu:
    return Menu(
        "ADMINISTRATOR MENU",
        [
            MenuItem("User management", lambda: build_user_admin_menu().run(), shortcut="um"),
            MenuItem("Book management", lambda: build_book_menu().run(), shortcut="bm"),
            MenuItem("Circulation management", circulation_flow, shortcut="cm"),
            MenuItem("System statistics", statistics_flow, shortcut="st"),
            MenuItem("Data management & charts", lambda: build_data_menu().run(), shortcut="dm"),
            MenuItem("System logs", logs_flow, shortcut="lg"),
            MenuItem("Regular user functions", lambda: build_user_menu().run(), shortcut="uf"),
        ],
    )
