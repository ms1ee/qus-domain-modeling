"""Help information screens."""
from ui.console import print_header, pause
from ui.menu import Menu


def _input_formats():
    print_header("INPUT FORMAT INSTRUCTIONS")
    print("Student ID : 1-20 letters or digits, no special characters (e.g. 20240001)")
    print("Name       : 1-20 characters, Chinese or English letters, spaces, dots, hyphens")
    print("Password   : 1-64 characters, cannot be empty or only spaces")
    print("Contact    : optional, 1-30 characters, phone number or email address")
    print("Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended)")
    print("Book title : 1-30 characters | Author: 1-20 | Category: 1-10 | Publisher: 1-30")
    print("Stock      : non-negative whole number")
    print("Dates      : YYYY-MM-DD (e.g. 2024-09-01)")
    print("File paths : .json or .csv files for import; export defaults to data/export")
    pause()


def _function_descriptions():
    print_header("FUNCTION DESCRIPTIONS")
    print("Regular users : borrow (max 5 books at once, 30-day loan), return, reserve a")
    print("                book that is out of stock (queue number is given), and query")
    print("                books, book status and personal circulation history.")
    print("Administrators: user management (CRUD, privilege levels), book management")
    print("                (add, update, delete with confirmation, search), circulation")
    print("                management, system statistics and charts (saved to data/charts),")
    print("                data import/export (JSON/CSV), backup and restore (data/backup).")
    print("System        : all key operations and errors are logged to logs/system.log.")
    pause()


def _shortcut_keys():
    print_header("SHORTCUT KEY PROMPTS")
    print("Every menu item can be selected by its number or its letter shortcut.")
    print("Main menu   : l = login, r = register, i = system info, h = help, x = exit")
    print("User menu   : b = borrow, r = return, v = reserve, q = query, x = logout")
    print("Admin menu  : u = users, b = books, c = circulation, s = statistics,")
    print("              d = data import/export, k = backup, f = regular user functions, x = logout")
    print("Input prompts accept '/cancel' to abandon the current operation.")
    pause()


def show_help_menu():
    Menu("HELP CENTER", [
        ("1", "f", "Input format instructions", _input_formats),
        ("2", "d", "Function descriptions", _function_descriptions),
        ("3", "k", "Shortcut key prompts", _shortcut_keys),
    ], back_label="Back", back_shortcut="x").run()
