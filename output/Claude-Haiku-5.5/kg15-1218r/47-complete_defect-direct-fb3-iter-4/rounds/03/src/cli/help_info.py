"""Help information: input formats, function descriptions, and shortcut keys."""
from cli.console import ask, pause, print_title, show_error

INPUT_HELP = """
Input format instructions
  Student ID : 1-20 letters or digits only (no spaces or special characters).
  Name       : 1-20 characters; Chinese characters and English letters allowed.
  Password   : 1-64 characters, cannot be empty.
  Contact    : optional; phone number (e.g. +86 13800138000) or email address, max 30 characters.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Dates      : YYYY-MM-DD (e.g. 2024-05-31).
  Stock      : non-negative whole number.
  Import/export files: .json (list of records) or .csv (header row with field names).
"""

FUNCTION_HELP = """
Function descriptions
  Regular users : borrow a book (max 5 at a time, 30-day loan period), return a book,
                  reserve an unavailable book (queue number is shown), cancel a reservation,
                  search books, view personal circulation records, view book status.
  Administrators: user management (register, view, update, delete, privilege levels),
                  book management (add, update, delete, search, import/export),
                  circulation management (active loans, user records, forced return),
                  system statistics with PNG charts, data management (backup, restore,
                  import/export users and books, periodic backups).
  Book search   : title is a fuzzy match; author, category, book ID and publisher are exact.
  Deletions     : always ask for confirmation before proceeding.
  Cancel prompt : type /back at any input prompt to cancel the current operation.
"""

SHORTCUT_HELP = """
Shortcut keys
  Any menu option can be chosen by its number or its letter shortcut shown in [brackets].
  0 or q : go back to the previous menu (or exit from the main menu).
  ?      : show this help screen from any menu.
  /back  : cancel the current operation at an input prompt.
  Main menu: l = login, n = register, i = system info, h = help
  User menu: b = borrow, r = return, v = reserve, c = cancel reservation, f = search,
             m = my records, t = book status, p = change password
  Admin menu: u = user management, k = book management, c = circulation, s = statistics,
              d = data management, x = regular user functions
"""

_TOPICS = [
    ("Input format instructions", INPUT_HELP),
    ("Function descriptions", FUNCTION_HELP),
    ("Shortcut keys", SHORTCUT_HELP),
]


def help_menu():
    while True:
        print_title("Help")
        for number, (title, _) in enumerate(_TOPICS, start=1):
            print(f"  {number}. {title}")
        print("  0. Back")
        choice = ask("\nSelect a help topic: ")
        if choice in ("0", "q", ""):
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(_TOPICS):
            print(_TOPICS[int(choice) - 1][1])
            pause()
        else:
            show_error("Invalid help topic.")
    return None
