"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import pause, print_header, prompt

FORMAT_HELP = """
  Input format instructions
  -------------------------
  Student ID : 4-20 characters, letters and digits only (e.g. 2024001).
  Name       : 1-20 characters, Chinese or English letters (no < > ; ' " ` \\ characters).
  Password   : 6-20 characters, no spaces. Input is hidden while typing.
  Contact    : optional, up to 30 characters (phone number or e-mail).
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, up to 10 characters.  Publisher: optional, up to 30 characters.
  Date       : YYYY-MM-DD (e.g. 2024-09-01); the date must exist.
  Stock      : a non-negative whole number (e.g. 5).
  Files      : .json or .csv for data import; file paths may be absolute or relative.
"""

FUNCTION_HELP = """
  Function descriptions
  ---------------------
  Regular users : borrow (max 5 books), return, reserve a book that is out of stock,
                  cancel a reservation, search books, view book status, view history.
  Administrators: user management (add/list/view/update/change role/delete),
                  book management (add/update/delete/search/list/status),
                  circulation management (active loans, forced return, student history),
                  system statistics (totals, low stock < 3 copies, frequency, PNG charts),
                  data management (export users CSV, export books JSON, import JSON/CSV,
                  backup and restore). Administrators may borrow up to 10 books.
  Loan period   : 30 days. Loans past the due date are shown as Overdue.
  Reservations  : a first-come, first-served queue. When a book is returned, the first
                  reserver is notified.
"""

SHORTCUT_HELP = """
  Shortcut keys and navigation
  ----------------------------
  Type the option number OR its shortcut letter, then press Enter.
  ?  Show help at any menu.
  b  Go back to the previous menu (from the main menu, b exits the program).
  /cancel  Type at any input prompt to cancel the current operation.
  Critical actions (deleting books or users, restores) ask for y/n confirmation.
"""

TOPICS = {"1": FORMAT_HELP, "2": FUNCTION_HELP, "3": SHORTCUT_HELP}


def show_help():
    while True:
        print_header("HELP")
        print("  [1] Input format instructions")
        print("  [2] Function descriptions")
        print("  [3] Shortcut keys and navigation")
        print("  [b] Back")
        choice = prompt("Select a help topic").lower()
        if choice in ("b", "back", ""):
            return
        if choice in TOPICS:
            print(TOPICS[choice])
            pause()
        else:
            print("  Invalid choice.")
