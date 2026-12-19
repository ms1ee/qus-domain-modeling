"""Help information: input formats, function descriptions and shortcut keys."""

from cli.console import Menu, MenuItem, pause, print_section
from config.settings import BORROW_LIMIT, FILE_PATHS, LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD


def _show_input_formats() -> None:
    print_section("Input format instructions")
    print("Student ID : 1-20 letters or digits, e.g. 2024001 or stu01. No spaces or symbols.")
    print("Name       : 1-20 characters; letters, Chinese characters, spaces, . ' - allowed.")
    print("Password   : cannot be empty; up to 64 characters (alphanumeric recommended).")
    print("Contact    : optional, up to 30 characters; phone number or e-mail address.")
    print("Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).")
    print("Title      : 1-30 characters.   Author: 1-20 characters.   Category: up to 10 characters.")
    print("Publisher  : up to 30 characters.")
    print("Pub. date  : YYYY-MM-DD, e.g. 2023-09-01.")
    print("Stock      : non-negative whole number, e.g. 5.")
    print("Any prompt : type /back to cancel the current operation.")


def _show_function_descriptions() -> None:
    print_section("Function descriptions")
    print("Login               : sign in with student ID and password.")
    print("Registration        : create a regular user account.")
    print(f"Borrow              : borrow a book (max {BORROW_LIMIT} books, {LOAN_PERIOD_DAYS}-day loan period).")
    print("Return              : return a borrowed book; the reservation queue is notified.")
    print("Reserve             : join the queue for an out-of-stock book.")
    print("Search              : title (partial), author, category, book ID, publisher; combinable.")
    print("Book status         : details, current loans and the reservation queue of a book.")
    print("My records          : your loans, reservations and returned books.")
    print("User management     : list, register, update, delete users and change permissions.")
    print("Book management     : add, update, delete, list and search books.")
    print("Circulation         : view all loans, borrow/return on behalf of a user, view queues.")
    print(f"Statistics          : totals, low-stock books (< {LOW_STOCK_THRESHOLD} copies), "
          "circulation ranking, PNG charts.")
    print("Data                : export users (CSV) and books (JSON/CSV); import JSON/CSV; backup and restore.")


def _show_shortcut_keys() -> None:
    print_section("Shortcut keys")
    print("Enter a menu number, or the letter shown in brackets next to an option.")
    print("0 : go back to the previous menu (main menu: exit the system)")
    print("h : open help from any menu that offers it")
    print("/back : cancel the current input prompt")
    print("Ctrl+C : interrupt and exit the program safely")


def _show_data_formats() -> None:
    print_section("Import / export formats")
    print("Book import   : JSON list (or {\"books\": [...]}) or CSV with headers.")
    print("                Fields: BookName/title, BookId/isbn, Auth/author, Category, Publisher,")
    print("                PublishTime, NumStorage/stock.")
    print("User import   : JSON list or CSV with headers. Fields: StudentId, Name, Password,")
    print("                Tel/contact, IsAdmin (1 = administrator). Passwords are hashed on import.")
    print(f"Files         : exports go to {FILE_PATHS['export_dir']}")
    print(f"                backups go to {FILE_PATHS['backup_dir']}")
    print(f"                charts go to {FILE_PATHS['charts_dir']}")
    print(f"                logs go to {FILE_PATHS['log_file']}")
    print("Default admin : student ID 'admin', password 'admin123' (change it after first use).")


def _page(show_fn):
    def action():
        show_fn()
        pause()
    return action


def show_help_menu() -> None:
    """Display the help menu (instructions, function descriptions, shortcut keys)."""
    items = [
        MenuItem("Input format instructions", _page(_show_input_formats)),
        MenuItem("Function descriptions", _page(_show_function_descriptions)),
        MenuItem("Shortcut keys", _page(_show_shortcut_keys)),
        MenuItem("Import / export formats and file locations", _page(_show_data_formats)),
    ]
    Menu("Help Information", items, back_label="Back").run()
