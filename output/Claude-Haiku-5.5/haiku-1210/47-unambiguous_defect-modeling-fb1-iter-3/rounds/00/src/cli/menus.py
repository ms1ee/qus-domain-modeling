"""Multi-level menu system with number and shortcut-letter navigation."""
from cli import flows
from cli.console import CANCEL_TOKEN, CancelInput, ask, ask_yes_no, pause, print_header, print_result, read_secret
from services.auth_service import auth_service
from utils.logger import log_error


def run_menu(title, items, back_label="Back"):
    """Show a menu until the user chooses 0. items: list of (label, shortcut, handler)."""
    while True:
        print_header(title)
        for number, (label, shortcut, _handler) in enumerate(items, start=1):
            print(f"  {number}. {label:<34} [{shortcut}]")
        print(f"  0. {back_label}")
        print("  ?. Help  (number or shortcut letter, 0 to go back, ? for help)")
        choice = ask("Select> ")
        if choice == "0":
            return
        if choice == "?":
            help_menu()
            continue
        item = _match(choice, items)
        if item is None:
            print("  ! Invalid choice. Please try again.")
            continue
        _run_handler(item[0], item[2])


def _match(choice, items):
    key = choice.strip().upper()
    if not key:
        return None
    if key.isdigit():
        index = int(key)
        return items[index - 1] if 1 <= index <= len(items) else None
    for item in items:
        if item[1].upper() == key:
            return item
    return None


def _run_handler(label, handler):
    try:
        handler()
    except CancelInput:
        print("  Cancelled.")
    except EOFError:
        raise
    except Exception as exc:  # keep the application running on unexpected errors
        log_error("MENU", f"{label}: {exc!r}")
        print("  ! An unexpected error occurred. The action was not completed; details were logged.")


# ----- top level ---------------------------------------------------------------
def login_flow():
    print_header("User Login")
    print("  Type /cancel as the Student ID to go back.")
    sid = ask("Student ID: ")
    if not sid or sid.lower() == CANCEL_TOKEN:
        print("  Login cancelled.")
        return
    password = read_secret("Password: ")
    ok, msg = auth_service.login(sid, password)
    print_result(ok, msg)
    if not ok:
        return
    try:
        if auth_service.is_admin():
            admin_menu()
        else:
            user_menu()
    finally:
        auth_service.logout()
        print("  You have been logged out.")


def main_menu():
    items = [
        ("User login", "L", login_flow),
        ("New user registration", "R", flows.register_flow),
        ("System information", "I", flows.system_info),
        ("Help", "H", help_menu),
    ]
    run_menu("LIBRARY MANAGEMENT SYSTEM - MAIN MENU", items, back_label="Exit system")


# ----- regular user -------------------------------------------------------------
def query_menu():
    items = [
        ("Search books", "S", flows.search_flow),
        ("Book status", "T", flows.book_status_flow),
        ("My circulation history", "H", flows.history_flow),
    ]
    run_menu("QUERY", items)


def _user_items():
    return [
        ("Borrow a book", "B", flows.borrow_flow),
        ("Return a book", "R", flows.return_flow),
        ("Reserve a book", "V", flows.reserve_flow),
        ("Cancel a reservation", "C", flows.cancel_reservation_flow),
        ("Query (search / status / history)", "Q", query_menu),
    ]


def user_menu():
    run_menu(f"USER MENU - {auth_service.current_user.name}", _user_items(), back_label="Logout")


def user_functions_menu():
    run_menu(f"REGULAR USER FUNCTIONS - {auth_service.current_user.name}", _user_items(), back_label="Back")


# ----- administrator -------------------------------------------------------------
def admin_menu():
    items = [
        ("User management", "U", user_management_menu),
        ("Book management", "K", book_management_menu),
        ("Circulation management", "C", circulation_menu),
        ("System statistics", "S", stats_menu),
        ("Data import / export / backup", "D", data_menu),
        ("Regular user functions", "F", user_functions_menu),
    ]
    run_menu(f"ADMIN MENU - {auth_service.current_user.name}", items, back_label="Logout")


def book_management_menu():
    items = [
        ("Add a book", "A", flows.add_book_flow),
        ("Update a book", "U", flows.update_book_flow),
        ("Delete a book", "D", flows.delete_book_flow),
        ("Search books", "S", flows.search_flow),
        ("Book status", "T", flows.book_status_flow),
        ("List all books", "L", flows.list_books_flow),
    ]
    run_menu("ADMIN - BOOK MANAGEMENT", items)


def user_management_menu():
    items = [
        ("List all users", "L", flows.list_users_flow),
        ("View user details", "V", flows.view_user_flow),
        ("Register a new user", "N", flows.register_flow),
        ("Update user profile", "E", flows.update_user_flow),
        ("Delete user account", "D", flows.delete_user_flow),
        ("Change user permission", "P", flows.set_role_flow),
    ]
    run_menu("ADMIN - USER MANAGEMENT", items)


def circulation_menu():
    items = [
        ("List active loans", "A", flows.list_loans_flow),
        ("Return a book on behalf of a user", "R", flows.admin_return_flow),
        ("Reservation queue of a book", "Q", flows.book_status_flow),
    ]
    run_menu("ADMIN - CIRCULATION MANAGEMENT", items)


def stats_menu():
    items = [
        ("Summary statistics", "S", flows.summary_flow),
        ("Generate charts (PNG)", "C", flows.charts_flow),
    ]
    run_menu("ADMIN - SYSTEM STATISTICS", items)


def data_menu():
    items = [
        ("Export users (CSV)", "E", flows.export_users_flow),
        ("Export books (JSON)", "O", flows.export_books_flow),
        ("Import users (JSON/CSV)", "I", flows.import_users_flow),
        ("Import books (JSON/CSV)", "M", flows.import_books_flow),
        ("Back up database now", "B", flows.backup_flow),
        ("Restore database from backup", "K", flows.restore_flow),
    ]
    run_menu("ADMIN - DATA MANAGEMENT", items)


# ----- help ----------------------------------------------------------------------
def _input_help():
    print_header("Input Format Instructions")
    print("  Student ID : 4-10 characters, letters and digits only (e.g. S2024001).")
    print("  Name       : 1-20 characters; letters, Chinese characters, spaces, . ' -")
    print("  Password   : 6-32 characters, no spaces. Stored as an MD5 hash.")
    print("  Contact    : optional; phone number (e.g. +86 13800000000) or e-mail.")
    print("  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended).")
    print("  Title      : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, max 10.  Publisher: optional, max 30.")
    print("  Date       : YYYY-MM-DD, must be a real calendar date.")
    print("  Stock      : non-negative whole number.")
    print("  File import: JSON (list of records, or object with 'users'/'books' list) or CSV with a header row.")
    pause()


def _function_help():
    print_header("Function Descriptions")
    print("  Regular users : Borrow, return, reserve, cancel reservation, search books,")
    print("                  book status and personal circulation history.")
    print("  Administrators: User management, book management, circulation management,")
    print("                  system statistics and charts, data import/export and backup/restore.")
    print("  Loan rules    : 5 active loans for regular users, 10 for administrators;")
    print("                  loans last 30 days; reservations form a first-come queue.")
    print("  Low stock     : books with fewer than 3 copies available appear in statistics.")
    pause()


def _shortcut_help():
    print_header("Shortcut Keys and Navigation")
    print("  Type the number shown in a menu, or the letter in brackets, and press Enter.")
    print("  0        : go back to the previous menu (Exit system at the main menu).")
    print("  ?        : open the help menu from any menu.")
    print("  /cancel  : abort the current form or prompt (typed at any input field).")
    print("  Ctrl+C   : interrupt and exit the program safely.")
    pause()


def help_menu():
    items = [
        ("Input format instructions", "I", _input_help),
        ("Function descriptions", "F", _function_help),
        ("Shortcut keys and navigation", "S", _shortcut_help),
    ]
    run_menu("HELP", items, back_label="Back")
