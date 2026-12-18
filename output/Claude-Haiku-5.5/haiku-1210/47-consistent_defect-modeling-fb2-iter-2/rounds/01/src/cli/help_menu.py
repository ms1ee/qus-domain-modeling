"""Help center with input formats, function descriptions and shortcut keys."""
from cli.console import pause, print_header
from cli.menu import Menu, MenuItem

INPUT_FORMATS = """
  Student ID : 1-20 letters or digits only (no spaces or symbols).
  Password   : 6-32 characters. Stored as an MD5 hash.
  Name       : 1-20 characters; Chinese characters, letters, spaces, . ' -
  Contact    : optional; phone number (e.g. +1 555-0100) or email address (max 30).
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Title      : 1-30 characters.     Author   : 1-20 characters.
  Category   : optional, 1-10 characters.
  Publisher  : optional, 1-30 characters.
  Pub. date  : optional, format YYYY-MM-DD (must be a real calendar date).
  Stock      : non-negative whole number.
  File path  : .json or .csv file for import; full path or backup number for restore.
  Cancel     : type /back at any prompt to abandon the current operation.
"""

FUNCTIONS = """
  Regular users : borrow (max 5 books; one copy per title at a time), return,
                  reserve a currently unavailable book (queue number), cancel a
                  reservation, view borrowing history, search books, view status.
  Administrators: manage user accounts and privilege levels, manage books (add,
                  update, delete with confirmation), monitor circulation (active,
                  overdue, reservation queue), view statistics and charts, import/
                  export JSON/CSV data, create/restore backups.
  Business rules: borrowing requires a logged-in user; a book with no available
                  copy cannot be borrowed; books with circulation records cannot
                  be deleted; reservations are served first-come, first-served.
"""

SHORTCUTS = """
  Main menu  : l login, r register, i system information, h help, q exit system
  User menu  : b borrow, u return, v reserve, c cancel reservation, m my records,
               s search books, i book status, h help, x logout
  Admin menu : u users, k books, c circulation, s statistics, d data import/export,
               p backup, r regular user functions, h help, x logout
  Any menu   : enter the number shown in brackets, or press 0 to go back.
"""


def _show(title, text):
    print_header(title)
    print(text)
    pause()


class HelpMenu:
    def __init__(self):
        self.menu = Menu(
            "HELP CENTER",
            [
                MenuItem("1", "i", "Input format instructions", lambda: _show("Input formats", INPUT_FORMATS)),
                MenuItem("2", "f", "Function descriptions", lambda: _show("Function descriptions", FUNCTIONS)),
                MenuItem("3", "k", "Shortcut keys", lambda: _show("Shortcut keys", SHORTCUTS)),
            ],
            exit_label="Back",
            exit_shortcut="b",
        )

    def run(self):
        self.menu.run()


def show_help():
    HelpMenu().run()
