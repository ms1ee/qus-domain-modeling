"""Help information: input formats, function descriptions, shortcut keys and default account."""
from cli.console import print_header, run_menu


def show_input_help():
    print_header("Input Format Instructions")
    print("  Student ID : letters and digits only, 1-20 characters, no special characters.")
    print("  Name       : 1-20 characters; Chinese or English letters, digits, spaces, dots, hyphens.")
    print("  Password   : cannot be empty; up to 64 characters.")
    print("  Contact    : optional; phone number or e-mail, up to 30 characters.")
    print("  Book ID    : 1-30 characters; letters, digits, hyphens, underscores, dots (ISBN recommended).")
    print("  Title      : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.")
    print("  Dates      : YYYY-MM-DD (for example 2024-03-15).")
    print("  Quantities : non-negative whole numbers.")
    print("  Search text: up to 100 characters; leave blank to skip a field.")
    print("  Critical actions (delete, restore, role change) require you to type 'yes'.")


def show_function_help():
    print_header("Function Descriptions")
    print("  Regular users: borrow, return, reserve (queue when out of stock), cancel reservation,")
    print("                 view own circulation records, search books, view book status, change password.")
    print("  Administrators: user management (CRUD and roles), book management (CRUD, search, status),")
    print("                 circulation management (active loans, overdue, reservation queue, return on behalf),")
    print("                 system statistics and PNG charts, data import/export (JSON/CSV), backup and restore.")
    print(f"  Loan period: 30 days. Borrowing limit: 5 books per user.")
    print("  Low stock: books with fewer than 3 copies are listed in system statistics.")


def show_shortcut_help():
    print_header("Shortcut Keys")
    print("  Every menu item can be selected by its number or by its shortcut key shown on screen.")
    print("  Main menu: l = login, rg = register, in = system information, h = help, q = exit.")
    print("  Submenus : b = back to the previous menu (or logout from the user/administrator menu).")
    print("  Example  : type 'bo' in the user menu to borrow a book, or '1'.")


def show_account_help():
    print_header("Default Administrator Account")
    print("  Student ID : admin")
    print("  Password   : admin123")
    print("  Created automatically when no administrator exists. Change the password in")
    print("  User management > Update user information after the first login.")


def show_help_menu():
    items = [
        (1, "fmt", "Input format instructions", show_input_help),
        (2, "fn", "Function descriptions", show_function_help),
        (3, "keys", "Shortcut keys", show_shortcut_help),
        (4, "acct", "Default administrator account", show_account_help),
    ]
    run_menu("HELP", items, back_label="Back to previous menu", back_shortcut="b")
