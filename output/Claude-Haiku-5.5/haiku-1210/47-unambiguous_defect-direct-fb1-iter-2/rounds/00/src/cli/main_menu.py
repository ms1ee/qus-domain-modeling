"""Main menu: login, registration, system information, help and exit."""
from cli.admin_menu import run_admin_menu
from cli.console import Menu, MenuItem, ask, info, section
from cli.user_admin_menu import register_user_flow
from cli.user_menu import run_user_menu
from services.auth_service import auth_service
from services.system_service import system_service

INPUT_FORMAT_HELP = [
    "Student ID : 4-10 letters or digits only (no spaces or symbols).",
    "Name       : 1-20 characters; Chinese or English letters, spaces, . ' and -.",
    "Password   : 6-20 characters, no control characters.",
    "Contact    : optional; a phone number (digits, +, -, spaces, brackets) or an email.",
    "Book ID    : 1-30 letters, digits or hyphens (ISBN recommended); must be unique.",
    "Title      : 1-30 characters.   Author: 1-20 characters.",
    "Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.",
    "Pub. date  : optional; standard format YYYY-MM-DD (e.g. 2023-09-01).",
    "Stock      : non-negative whole number (e.g. 0, 3, 12).",
]

FUNCTION_HELP = [
    "Regular users: borrow (max 5 books), return, reserve out-of-stock books, view records, search books.",
    "Administrators: user management, book management, circulation management, statistics,",
    "                data import/export and backup, plus all regular user functions.",
    "Loans last 30 days. Reservations form a first-come, first-served queue.",
    "Deleting users or books requires typing 'yes' to confirm.",
    "Charts (PNG) are saved to data/charts; backups are saved to data/backup.",
    "Activity and errors are recorded in logs/system.log.",
]

SHORTCUT_HELP = [
    "Main menu: l = login, r = register, i = system information, h = help, 0 = exit.",
    "Borrow menu: b = borrow, r = return, v = reserve, m = my records, s = search, t = status.",
    "Admin menu: u = users, k = books, c = circulation, s = statistics, d = data, f = user functions.",
    "Any menu: 0 or back = previous menu, ? or help = show menu help.",
    "Any data-entry prompt: /back = cancel the current form.",
]


def _login():
    section("Login")
    student_id = ask("Student ID")
    password = ask("Password", secret=True)
    ok, message = auth_service.login(student_id, password)
    if not ok:
        print(f"[ERROR] {message}")
        return
    print(f"[OK] {message}")
    try:
        if auth_service.is_admin():
            run_admin_menu()
        else:
            run_user_menu(back_label="Logout")
    finally:
        auth_service.logout()
        info("You have been logged out.")


def _register():
    register_user_flow()


def _system_info():
    section("System information")
    for key, value in system_service.get_system_info().items():
        print(f"  {key:<22}: {value}")


def _show_help(title_text, lines):
    section(title_text)
    for text in lines:
        print(f"  {text}")


def _help_menu():
    Menu(
        "HELP",
        [
            MenuItem("1", "i", "Input format instructions",
                     lambda: _show_help("Input format instructions", INPUT_FORMAT_HELP)),
            MenuItem("2", "f", "Function descriptions",
                     lambda: _show_help("Function descriptions", FUNCTION_HELP)),
            MenuItem("3", "s", "Shortcut keys", lambda: _show_help("Shortcut keys", SHORTCUT_HELP)),
        ],
        back_label="Back to main menu",
    ).run()


def run_main_menu():
    Menu(
        "LIBRARY MANAGEMENT SYSTEM - MAIN MENU",
        [
            MenuItem("1", "l", "Login", _login),
            MenuItem("2", "r", "Register a new account", _register),
            MenuItem("3", "i", "System information", _system_info),
            MenuItem("4", "h", "Help", _help_menu),
        ],
        back_label="Exit system",
    ).run()
