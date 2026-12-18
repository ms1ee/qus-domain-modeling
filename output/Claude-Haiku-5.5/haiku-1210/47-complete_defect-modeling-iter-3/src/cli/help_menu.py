"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import MenuItem, print_title, run_menu


def _show_input_formats():
    print_title("Input Format Instructions")
    print("  Student ID : 1-20 letters or digits, no spaces or special characters (e.g. 20230001)")
    print("  Name       : 1-20 characters, English or Chinese letters, spaces, dots, hyphens")
    print("  Password   : cannot be empty (max 64 characters)")
    print("  Contact    : optional; phone number (e.g. +86 13800000000) or e-mail address")
    print("  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended)")
    print("  Title      : 1-30 characters; Author: 1-20; Category: up to 10; Publisher: up to 30")
    print("  Date       : YYYY-MM-DD (e.g. 2024-05-01)")
    print("  Stock      : non-negative whole number")
    print("  Symbols    : < > { } | \\ ^ ~ ` ; \" are not accepted in text fields")
    print("  Import file: .json (list of records or {\"users\": [...], \"books\": [...]}) or .csv with headers")
    print("  At any prompt type /cancel to abort the current operation.")


def _show_function_descriptions():
    print_title("Function Descriptions")
    print("  Registration    : create a regular user account with student ID, name, password and contact")
    print("  Login           : regular users get the user menu; administrators get the admin menu")
    print("  Borrow          : borrow one copy of an available book (max 5 books, 30-day loan period)")
    print("  Return          : return a borrowed book; the next reservation in queue is notified")
    print("  Reserve         : join the queue for a book that is out of stock")
    print("  My records      : see currently borrowed books, reservations and history")
    print("  Search          : fuzzy title search; exact author, category, book ID, publisher filters")
    print("  Book status     : details, current borrowers and reservation queue of one book")
    print("  User management : list, add, update, delete users and change privilege levels")
    print("  Book management : add, update, delete (with confirmation) and search books")
    print("  Circulation     : borrow/return/reserve for a user, view active and overdue loans")
    print("  Statistics      : totals, low-stock books (stock < 3), circulation ranking, PNG charts")
    print("  Data            : export users (CSV) and books (JSON), import JSON/CSV, backup and restore")


def _show_shortcuts():
    print_title("Shortcut Keys")
    print("  Every menu option can be selected by its number or by its shortcut letter.")
    print("  0 or q : go back to the previous menu (or log out / exit at the top level)")
    print("  h      : open this help from any menu")
    print("  /cancel: abort the current input prompt")
    print("  Enter  : accept the current value shown in brackets when updating records")


def _show_business_rules():
    print_title("Borrowing Rules")
    print("  - A student may hold at most 5 books at the same time.")
    print("  - Each book can be borrowed once per student until it is returned.")
    print("  - Loan period is 30 days; books returned later are marked overdue.")
    print("  - Reservations are accepted only when no copy is available and the queue is")
    print("    shorter than the stock quantity. Queue numbers are first come, first served.")
    print("  - Books on loan cannot be deleted, and users with unreturned books cannot be deleted.")


def show_help_menu():
    items = [
        MenuItem("1", "i", "Input format instructions", _show_input_formats),
        MenuItem("2", "f", "Function descriptions", _show_function_descriptions),
        MenuItem("3", "k", "Shortcut key prompts", _show_shortcuts),
        MenuItem("4", "r", "Borrowing rules", _show_business_rules),
    ]
    run_menu("Help Information", items, back_label="Return to previous menu", allow_help=False)
