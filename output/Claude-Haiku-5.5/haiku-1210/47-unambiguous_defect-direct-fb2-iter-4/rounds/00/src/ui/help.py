"""Help center: input formats, function descriptions and shortcut keys."""
from ui.console import pause, print_header, show_menu

FORMAT_TEXT = """\
Student ID : 4-20 characters, letters and digits only (e.g. 2024001, stu8800).
Name       : 1-20 characters, Chinese or English letters, spaces, dots, apostrophes, hyphens.
Password   : 6-32 characters, no spaces. Stored as an MD5 hash.
Contact    : Optional, up to 30 characters. Phone number (e.g. +86 13800138000) or email.
Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended, e.g. 978-7-111-12345-6).
Title      : 1-30 characters.   Author: 1-20 characters.
Category   : Optional, up to 10 characters.   Publisher: Optional, up to 30 characters.
Date       : YYYY-MM-DD (a real calendar date), e.g. 2023-09-01. Optional for publication date.
Quantity   : Non-negative whole number (stock quantity).
File paths : Full or relative path to a .json or .csv file (UTF-8 encoded).
Cancel     : Type ! at any prompt to cancel the current operation.
"""

FUNCTIONS_TEXT = """\
REGULAR USER (after login)
  Borrow a book       : Borrow an available book. Limit: 3 books at a time, 30-day loan period.
  Return a book       : Return a borrowed book; stock is restored and the reservation queue is notified.
  Reserve a book      : Join the queue for a book that has no copies available.
  Cancel reservation  : Leave the reservation queue.
  Search books        : Fuzzy title search, or exact search by author, category, book ID or publisher.
  Book status         : Details, current loans and reservation queue of one book.
  My records          : Your current loans, reservations and returned history.

ADMINISTRATOR (in addition to the above)
  User management     : List, register, view, update, change role (admin/regular) or delete users.
  Book management     : Add, update, delete (after confirmation) and list books.
  Circulation         : View loans, overdue items and reservation queues; borrow, return or cancel
                        on behalf of a user.
  Statistics & charts : Totals, low-stock list (stock < 3), circulation ranking, PNG charts in data/charts.
  Import / export     : Export users (CSV) and books (JSON or CSV); import users or books (JSON or CSV).
  Backup & recovery   : Create a backup, list backups, restore from a backup in data/backup.
  Regular user funcs  : Opens the regular user menu.

Backups run automatically once every 24 hours. Logs are written to logs/system.log.
"""

SHORTCUTS_TEXT = """\
Every menu accepts:
  - the number shown in brackets, e.g. 1
  - the shortcut letter shown in the menu, e.g. w for "Borrow a book"
  - b : go back to the previous menu (or log out from the user menu)
  - 0 : same as b
  - h : open the help center from any menu
  - q : exit the system (main menu)
  - ! : cancel the current operation at any prompt
"""


def _show_text(title, text):
    print_header(title)
    print(text)
    pause()


def show_help_menu():
    """Show the help center menu until the user returns."""
    while True:
        choice = show_menu(
            "HELP CENTER",
            [("f", "Input format instructions"), ("d", "Function descriptions"), ("s", "Shortcut keys")],
            back_key="b",
            back_label="Return to previous menu",
            allow_help=False,
        )
        if choice == "b":
            return
        if choice == "f":
            _show_text("INPUT FORMAT INSTRUCTIONS", FORMAT_TEXT)
        elif choice == "d":
            _show_text("FUNCTION DESCRIPTIONS", FUNCTIONS_TEXT)
        elif choice == "s":
            _show_text("SHORTCUT KEYS", SHORTCUTS_TEXT)
