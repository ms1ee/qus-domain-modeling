"""Help information: input formats, function descriptions and shortcut keys."""

from cli.console import Menu, MenuItem, pause, print_title


def _input_formats() -> None:
    print_title("Help: Input Format Instructions")
    print("  Student ID : 1-20 letters or digits, no spaces or special characters.")
    print("  Name       : 1-20 characters, Chinese or English letters, spaces, '.', '-', apostrophe.")
    print("  Password   : 1-64 characters, cannot be empty. Stored as an MD5 hash.")
    print("  Contact    : optional; a phone number (digits, + - ( ) and spaces) or an email address.")
    print("  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).")
    print("  Title      : 1-30 characters.  Author: 1-20 characters.  Category: up to 10 characters.")
    print("  Publisher  : up to 30 characters.")
    print("  Dates      : YYYY-MM-DD, e.g. 2024-03-15.")
    print("  Quantities : non-negative whole numbers, e.g. 0, 5, 12.")
    print("  Files      : JSON (a list of records) or CSV (header row). Use .json or .csv extensions.")
    print("  Cancel     : type !cancel at any prompt to abort the current operation.")
    pause()


def _function_descriptions() -> None:
    print_title("Help: Function Descriptions")
    print("  Regular users : borrow, return, reserve/cancel reservation, search books,")
    print("                  personal records, book status query, change password.")
    print("  Administrators: user management (CRUD, roles), book management (CRUD, search),")
    print("                  circulation management (active loans, overdue, reservation queues),")
    print("                  statistics and charts, backup/restore, JSON/CSV import and export.")
    print("  Loan rules    : up to 5 books at a time, 30-day loan period, reservations when out of stock.")
    print("  Low stock     : books with fewer than 3 copies are listed in system statistics.")
    pause()


def _shortcut_keys() -> None:
    print_title("Help: Shortcut Keys")
    print("  Type the option number or the shortcut letter shown in brackets.")
    print("  0 or q : return to the previous menu (or log out from the role menu).")
    print("  h or ? : show help information from any menu.")
    print("  !cancel: cancel the current input operation.")
    print("  Enter  : continue after a message; leave optional fields blank.")
    pause()


def _permissions() -> None:
    print_title("Help: Roles and Default Account")
    print("  Default administrator account: student ID 'admin', password 'admin123'.")
    print("  Please change this password after the first login.")
    print("  New accounts created through registration are regular users.")
    print("  Administrators can promote users to administrator from User management.")
    pause()


def show_help_menu() -> None:
    Menu(
        "Help Information",
        [
            MenuItem("f", "Input format instructions", _input_formats),
            MenuItem("d", "Function descriptions", _function_descriptions),
            MenuItem("s", "Shortcut key prompts", _shortcut_keys),
            MenuItem("p", "Roles and default account", _permissions),
        ],
        back_label="Back to previous menu",
    ).run()
