"""Help information screens."""
from cli.menu import Menu, MenuItem, pause, print_header


def _show(title, lines):
    print_header(title)
    for line in lines:
        print(line)
    pause()


def show_input_format():
    _show("INPUT FORMAT INSTRUCTIONS", [
        "  Student ID : 1-20 letters or digits, no spaces or special characters.",
        "  Password   : 6-32 characters.",
        "  Name       : 1-20 characters; English or Chinese letters, spaces, '.', '-', apostrophe.",
        "  Contact    : optional; phone number (e.g. +1 555-1234) or email address; max 30 chars.",
        "  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended); must be unique.",
        "  Book title : 1-30 characters.   Author: 1-20 characters.",
        "  Category   : optional, max 10 characters.   Publisher: optional, max 30 characters.",
        "  Dates      : YYYY-MM-DD (e.g. 2023-09-01); the date must exist.",
        "  Stock      : non-negative whole number.",
        "  File paths : absolute path or path relative to the project folder.",
        "  Import files: JSON (list of records) or CSV (header row) in UTF-8.",
    ])


def show_function_descriptions():
    _show("FUNCTION DESCRIPTIONS", [
        "  Register       : create a regular user account.",
        "  Login          : regular users get the user menu; administrators get the admin menu.",
        "  Borrow         : borrow an available book (max 5 books for users, 10 for administrators).",
        "  Return         : return a borrowed book; the next reservation in queue is notified.",
        "  Reserve        : join the queue for a book that is out of stock.",
        "  Cancel reserve : leave the reservation queue.",
        "  Search         : find books by title (partial), author, category, book ID or publisher.",
        "  Book status    : view a book's stock, borrowers and reservation queue.",
        "  My history     : view your current loans, reservations and past returns.",
        "  User management: (admin) register, list, view, edit, change privilege, delete users.",
        "  Book management: (admin) add, update, delete, search and list books.",
        "  Circulation    : (admin) all active loans, overdue items, reservation queues.",
        "  Statistics     : (admin) totals, low-stock books, circulation ranking, PNG charts.",
        "  Data management: (admin) import/export JSON/CSV, backup now, restore backup.",
        "  System log     : (admin) view recent system log entries.",
    ])


def show_shortcut_keys():
    _show("SHORTCUT KEYS", [
        "  Every menu option can be selected by its number or its shortcut letter.",
        "  b  : back to the previous menu",
        "  ?  : shortcut help for the current menu",
        "  cancel : type at any input prompt to abort the current operation",
        "  Ctrl+C : interrupt the program (data already saved is kept)",
    ])


def show_business_rules():
    _show("BUSINESS RULES", [
        "  * Borrowing requires login and an available copy.",
        "  * You cannot borrow the same book twice at the same time.",
        "  * Borrowing limits: 5 books (regular users), 10 books (administrators).",
        "  * Loan period: 30 days; items past the due date are shown as OVERDUE.",
        "  * Reservations are only possible when no copy is available (first come, first served).",
        "  * Books with circulation records cannot be deleted.",
        "  * Users with active loans or reservations cannot be deleted.",
        "  * Books with fewer than 3 copies are listed as low stock in statistics.",
        "  * Default administrator account: admin (change its password after first login).",
    ])


def run_help_menu():
    menu = Menu("HELP INFORMATION", [
        MenuItem("1", "i", "Input format instructions", show_input_format),
        MenuItem("2", "f", "Function descriptions", show_function_descriptions),
        MenuItem("3", "s", "Shortcut keys", show_shortcut_keys),
        MenuItem("4", "r", "Business rules", show_business_rules),
    ])
    menu.run()
