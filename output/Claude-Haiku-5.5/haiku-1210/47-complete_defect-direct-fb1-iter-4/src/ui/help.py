"""Help screens: input formats, function descriptions, shortcuts and business rules."""

from ui.console import GENERAL_HELP, choose, pause, print_title

HELP_OPTIONS = [
    ("1", "Input format instructions", None),
    ("2", "Function descriptions", None),
    ("3", "Keyboard shortcut keys", None),
    ("4", "Business rules", None),
    ("0", "Back to previous menu", None),
]

INPUT_FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID     : 1-20 characters, letters and digits only (no spaces or symbols).
  Name           : 1-20 characters; letters (Chinese or English), spaces, '.', '-', "'".
  Password       : cannot be empty; up to 64 characters; alphanumeric recommended.
  Contact        : optional; up to 30 characters (phone number or email).
  Book ID        : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Book title     : 1-30 characters.
  Author         : 1-20 characters.
  Category       : optional; up to 10 characters.
  Publisher      : optional; up to 30 characters.
  Publish date   : optional; YYYY-MM-DD (for example 2023-05-17).
  Stock quantity : non-negative whole number.
  Import files   : .json (list of records or {"users": [...]} / {"books": [...]}) or .csv
                   with a header row.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Login / Register : sign in with student ID and password, or create a regular account.
  Borrow           : borrow an available book (max 5 books; loan period 30 days).
  Return           : return a book you have on loan; the next reservation is notified.
  Reserve          : queue for a book that has no copies left; you get a queue number.
  Query            : search books, view your loans, reservation queue and history,
                     or check the detailed status of any book.
  User management  : (administrator) list, add, view, update, change role or delete users.
  Book management  : (administrator) add, update, delete, search and list books.
  Circulation      : (administrator) view loans, overdue items, reservation queues.
  Statistics       : (administrator) totals, low-stock list, circulation ranking, charts.
  Data management  : (administrator) import/export users and books, backup and restore,
                     periodic backup and system log viewer.
"""

SHORTCUT_HELP = """
KEYBOARD SHORTCUTS
  h   help            b   back to previous menu        q   quit the program
  /b  cancel at any input prompt
  Menu shortcuts (letters shown in brackets next to options), for example:
  Main menu: l = login, r = register, s = system information, e = exit system
  User menu: o = borrow, n = return, v = reserve, y = query
  Admin menu: u = users, k = books, c = circulation, t = statistics,
              f = regular user functions, d = data management
"""

BUSINESS_RULES_HELP = """
BUSINESS RULES
  - A user may hold at most 5 books at the same time.
  - A loan lasts 30 days; loans past that date are shown as OVERDUE.
  - Borrowing needs at least one available copy; otherwise reserve the book.
  - Reservations form a first-come, first-served queue limited by the copies on loan.
  - Books with fewer than 3 copies in stock appear in the low-stock report.
  - Books with active loans or reservations, and users with active loans, cannot be deleted.
"""


def show_help_menu():
    """Display the help menu until the user goes back."""
    while True:
        choice = choose("HELP INFORMATION", HELP_OPTIONS)
        if choice in ("0", "b"):
            return
        if choice == "1":
            print_title("INPUT FORMAT")
            print(INPUT_FORMAT_HELP)
        elif choice == "2":
            print_title("FUNCTIONS")
            print(FUNCTION_HELP)
        elif choice == "3":
            print_title("SHORTCUTS")
            print(SHORTCUT_HELP)
        elif choice == "4":
            print_title("BUSINESS RULES")
            print(BUSINESS_RULES_HELP)
        pause()


def show_general_help():
    print(GENERAL_HELP)
