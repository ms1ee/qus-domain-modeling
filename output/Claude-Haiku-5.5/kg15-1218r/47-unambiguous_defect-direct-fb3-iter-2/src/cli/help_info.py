"""Help screens: input formats, function descriptions and shortcut keys."""
from cli.menu_helpers import Menu, print_banner, show_shortcut_help


def show_input_format_help():
    print_banner("Input Format Instructions")
    print("Student ID : 4-10 letters or digits, no spaces or symbols (e.g. 2024001).")
    print("Name       : 1-20 characters; English or Chinese letters, spaces, . ' -")
    print("Password   : 6-20 characters, cannot be blank.")
    print("Contact    : optional, up to 30 characters (phone number or e-mail).")
    print("Book ID    : 1-30 letters, digits or hyphens (ISBN style recommended).")
    print("Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.")
    print("Dates      : YYYY-MM-DD (e.g. 2023-09-01). Optional where stated.")
    print("Stock      : non-negative whole number.")
    print("Files      : JSON (list of records) or CSV with a header row, for import.")
    print("Illegal characters such as < > ; \" ' \\ ` { } | are rejected in text fields.")


def show_function_help():
    print_banner("Function Descriptions")
    print("Regular users:")
    print("  Borrow       - borrow an available book (limit 5 books; no duplicate loans).")
    print("  Return       - return a book you borrowed; stock is updated automatically.")
    print("  Reserve      - join the queue for a book that is out of stock.")
    print("  Cancel       - leave a reservation queue.")
    print("  Records      - view current loans, reservations and past circulation history.")
    print("  Search       - search books by title, author, category, book ID or publisher.")
    print("Administrators additionally have:")
    print("  User management   - list, add, update, delete users; grant or revoke admin rights.")
    print("  Book management   - add, update, delete books; search; batch import and export.")
    print("  Circulation       - borrow, return or reserve on behalf of a user; list active loans.")
    print("  Statistics        - totals, overdue loans, low-stock books, circulation ranking, charts.")
    print("  Data              - export users (CSV) and books (JSON/CSV), import data, backup and restore.")
    print("Loan period is 30 days. Administrators may hold up to 10 books.")


def show_help_menu():
    Menu("Help Information", [
        ("Input format instructions", "f", show_input_format_help),
        ("Function descriptions", "d", show_function_help),
        ("Shortcut keys", "k", show_shortcut_help),
    ]).run()
