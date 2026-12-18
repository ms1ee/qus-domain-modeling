"""Help information: input formats, function descriptions, shortcut keys and borrowing rules."""
from ui.console import choose, press_enter

INPUT_FORMATS = """
Input format instructions
  Student ID : 1-20 characters, letters and digits only (no special characters).
  Password   : 6-40 characters. Stored as an MD5 hash, never in plaintext.
  Name       : 1-20 characters; letters (Chinese or English), digits, spaces, . ' -
  Contact    : optional; phone number (e.g. +86 13800138000) or e-mail address.
  Book ID    : 1-30 characters, letters/digits/'-'/'_' (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD, must be a real calendar date (e.g. 2024-02-29).
  Stock      : non-negative whole number.
  Typing 'cancel' at most prompts aborts the current operation.
"""

FUNCTIONS = """
Function descriptions
  Login / Register : sign in with your student ID, or create a regular user account.
  Regular users    : borrow, return, reserve (queue) and query your own records.
  Administrators   : manage users and books, circulation, statistics, data import/export,
                     backups, and every regular user function.
  Books            : add, update, delete (only without circulation records), search by
                     title (fuzzy), author, category, book ID or publisher, view status.
  Statistics       : totals, low-stock books (stock < 5), circulation frequency, PNG charts
                     saved to data/charts.
  Data             : export users (CSV/JSON) and books (JSON/CSV), import from JSON or CSV,
                     create/restore database backups in data/backup.
  Logs             : logs/operation.log (business operations) and logs/system.log (events, errors).
"""

SHORTCUTS = """
Shortcut keys
  Every menu item can be chosen by its number or by the shortcut letter shown in brackets.
  Main menu  : l login, r register, i system info, h help, q exit
  User menu  : b borrow, t return, v reserve, c cancel reservation, m my records,
               s search, d book status, x back
  Admin menu : u users, b books, c circulation, s statistics, d data tools, f user functions, x logout
  Back/exit  : the item numbered 0 returns to the previous menu.
"""

RULES = """
Borrowing and reservation rules
  - Regular users may hold up to 5 books at a time; administrators up to 10.
  - A user may hold at most 2 copies of the same book.
  - Books with no stock cannot be borrowed; use 'reserve' to join the waiting queue.
  - Reservations are limited to the stock quantity and served first-come, first-served.
  - The loan period is 30 days; items past the due date are shown as overdue.
  - Returning a book notifies the next user in the reservation queue.
"""

TOPICS = {"1": INPUT_FORMATS, "2": FUNCTIONS, "3": SHORTCUTS, "4": RULES}


def run_help_menu():
    while True:
        choice = choose("HELP", [
            ("1", "i", "Input format instructions"),
            ("2", "f", "Function descriptions"),
            ("3", "k", "Shortcut keys"),
            ("4", "r", "Borrowing and reservation rules"),
            ("0", "b", "Back"),
        ])
        if choice == "0":
            return
        print(TOPICS[choice])
        press_enter()
