"""Help content: input formats, function descriptions and shortcut keys."""

from ui.console import Menu, MenuItem, pause, print_heading


def show_input_formats():
    print_heading("INPUT FORMAT INSTRUCTIONS")
    print("  Student ID : 4-20 letters or digits, no spaces or special characters (e.g. S2024001)")
    print("  Name       : 1-20 characters; letters (Chinese or English), spaces, . ' -")
    print("  Password   : 6-32 characters, no spaces; you will be asked to confirm it")
    print("  Contact    : optional; phone number (e.g. +86 138-0000-0000) or e-mail address")
    print("  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended)")
    print("  Title      : 1-30 characters; Author: 1-20; Publisher: up to 30; Category: up to 10")
    print("  Date       : YYYY-MM-DD, must be a real calendar date (e.g. 2023-09-01)")
    print("  Quantity   : non-negative whole number (e.g. 0, 3, 12)")
    pause()


def show_function_descriptions():
    print_heading("FUNCTION DESCRIPTIONS")
    print("  Regular users:")
    print("    Borrow     - borrow a book (max 5 books at a time, 30-day loan period)")
    print("    Return     - return a book you borrowed; the reservation queue is updated")
    print("    Reserve    - join the queue for a book with no free copies")
    print("    Search     - find books by title (fuzzy), author, category, publisher or ID")
    print("    History    - view current loans, reservations and past records")
    print("    Status     - view a book's details and its circulation status")
    print("  Administrators (also have all regular user functions, max 10 loans):")
    print("    User management   - list, view, register, update, change role, delete users")
    print("    Book management   - add, update, delete, search and view books")
    print("    Circulation       - view active loans, reservation queue, overdue items, force return")
    print("    Statistics        - totals, low-stock books (< 3 copies), circulation ranking, PNG charts")
    print("    Data              - export users (CSV/JSON), books (JSON/CSV); import JSON/CSV files")
    print("    Backup & recovery - create, list, restore backups; automatic daily backups")
    pause()


def show_shortcut_keys():
    print_heading("SHORTCUT KEYS")
    print("  Numbers select the listed option; each option may also use its letter shortcut.")
    print("  0 or b  - go back to the previous menu (or log out from the top user menu)")
    print("  h       - show help and shortcut keys")
    print("  !cancel - abandon the current operation at any input prompt")
    print("  Main menu: l = login, r = register, i = system information, h = help, x = exit")
    print("  User menu: o = borrow, e = return, v = reserve, s = search, m = history, t = status, l = logout")
    print("  Admin menu: u = users, k = books, c = circulation, s = statistics, d = data, p = backup")
    pause()


def show_help_menu():
    menu = Menu("HELP", [
        MenuItem("Input format instructions", show_input_formats),
        MenuItem("Function descriptions", show_function_descriptions),
        MenuItem("Shortcut keys", show_shortcut_keys),
    ], back_label="Back to main menu")
    return menu.run()
