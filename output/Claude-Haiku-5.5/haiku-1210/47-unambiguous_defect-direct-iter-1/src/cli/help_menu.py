"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import Menu, pause, print_header

INPUT_FORMAT_HELP = """
  Input format instructions
  -------------------------
  Student ID : 4-10 letters or digits (no spaces or special characters), e.g. STU2024 or ADMIN01
  Name       : 1-20 characters; letters, digits, spaces, dots, hyphens, apostrophes (Chinese allowed)
  Password   : 6-20 characters, no spaces
  Contact    : optional; phone number (digits, +, - and spaces) or an e-mail address (max 30)
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN style recommended), must be unique
  Title      : 1-30 characters
  Author     : 1-20 characters
  Category   : optional, 1-10 characters
  Publisher  : optional, 1-30 characters
  Pub. date  : optional, YYYY-MM-DD (must be a real calendar date)
  Stock      : non-negative whole number
  Import JSON: a list of objects (or an object with "books" / "users" lists). Book keys: BookName,
               BookId, Auth, Category, Publisher, PublishTime, NumStorage. User keys: StudentId, Name,
               Password (plain text), tel.
  Import CSV : header row with the same column names as above.
"""

FUNCTION_HELP = """
  Function descriptions
  ---------------------
  Regular users : borrow books (max 5 at a time), return books, reserve out-of-stock books
                  (queue), cancel reservations, view personal records, search books, query book status.
  Administrators: everything above (borrow limit 10), plus user management (register, view, update,
                  change permission level, delete), book management (add, update, delete, search,
                  list), circulation management (active/overdue loans, reservation queues, frequency),
                  system statistics with PNG charts, data export/import (CSV users, JSON books),
                  database backup/restore, automatic backups and system log viewing.
  Loan period   : 30 days. Loans past the due date are shown as OVERDUE.
  Reservations  : only for books with no free copies; queue is first-come, first-served.
  Low stock     : books with fewer than 3 copies are listed in system statistics.
"""

SHORTCUT_HELP = """
  Shortcut keys
  -------------
  Type the option number or the shortcut letter shown in brackets, e.g. "B" for Borrow.
  0            : go back to the previous menu (or exit the system from the main menu)
  ?            : show help for the current menu (when available)
  /cancel      : abort the current operation at any prompt
  Ctrl+C / EOF : leave the program safely
"""


class HelpMenu:
    def __init__(self):
        self.menu = Menu("Help Information", [
            ("Input format instructions", lambda: self._show(INPUT_FORMAT_HELP), "I"),
            ("Function descriptions", lambda: self._show(FUNCTION_HELP), "F"),
            ("Shortcut key prompts", lambda: self._show(SHORTCUT_HELP), "S"),
        ])

    def run(self):
        self.menu.run()

    @staticmethod
    def _show(text):
        print_header("Help")
        print(text)
        pause()
