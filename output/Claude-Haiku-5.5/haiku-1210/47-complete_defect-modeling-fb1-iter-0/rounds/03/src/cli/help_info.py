"""Help screens for the command-line interface."""


def _show_input_formats():
    print("""
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 letters or digits only (e.g. 2024001). No spaces or symbols.
  Name       : 1-20 characters; Chinese or English letters, spaces, dots and hyphens.
  Password   : required, up to 64 characters. Stored only as an MD5 hash.
  Contact    : optional, up to 30 characters; phone (e.g. +86 13800000000) or email.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters. Author: 1-20. Category: up to 10. Publisher: up to 30.
  Date       : YYYY-MM-DD (e.g. 2024-03-15). Must be a real calendar date.
  Quantity   : whole number, 0 or greater.
  Confirmations: type y or yes to confirm; any other answer cancels the action.
  Import files: .json (list of records) or .csv (header row with column names).
""")


def _show_function_descriptions():
    print("""
FUNCTION DESCRIPTIONS
  Regular users:
    Borrow    - borrow a book if stock is available and the loan limit (5) is not reached.
    Return    - return a borrowed book; stock is restored and the reservation queue is notified.
    Reserve   - join the reservation queue for a book that is out of stock.
    Query     - search books (title fuzzy; author/category/publisher/ID exact),
                view book status and your circulation history.
  Administrators (in addition to all regular user functions):
    User management   - list, add, view, update, delete users and change permissions.
    Book management   - add, update, delete (with confirmation), search and list books.
    Circulation       - view active loans, borrow/return on behalf of a student, view queues.
    Statistics        - totals, low-stock list (< 3 copies), circulation frequency, PNG charts.
    Data              - export users (CSV) and books (JSON); import books/users (JSON or CSV).
    Backup            - create, list and restore database backups (data/backup).
    System log        - view the latest entries of logs/system.log.
""")


def _show_shortcut_keys():
    print("""
SHORTCUT KEYS
  Every menu accepts its number OR its shortcut letter (case-insensitive).
  0 or x   - go back to the previous menu (main menu: exit the system)
  h        - open this help screen from any menu
  Example  - in the main menu, type 'l' (or 1) to log in.
""")


def show_help_menu():
    """Interactive help screen with three topics."""
    while True:
        print("\n" + "=" * 64)
        print("  HELP")
        print("=" * 64)
        print("  1. Input format instructions  [1]")
        print("  2. Function descriptions      [2]")
        print("  3. Shortcut keys              [3]")
        print("  0. Back                       [0 or x]")
        choice = input("Select help topic: ").strip().lower()
        if choice in ("0", "x", "b", ""):
            return
        if choice == "1":
            _show_input_formats()
        elif choice == "2":
            _show_function_descriptions()
        elif choice == "3":
            _show_shortcut_keys()
        else:
            print("  Invalid option.")
