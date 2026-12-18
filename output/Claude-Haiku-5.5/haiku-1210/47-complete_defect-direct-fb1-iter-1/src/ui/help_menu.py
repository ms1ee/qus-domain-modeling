"""Help information: input formats, function descriptions, shortcut keys and rules."""
from ui.base_menu import Menu, MenuItem
from ui.console import print_section

INPUT_FORMATS = """
Student ID : letters and digits only (no spaces or special characters), 1-20 characters.
Name       : 1-20 characters; letters of any language, spaces, dots, apostrophes, hyphens.
Password   : not empty, up to 64 characters. Stored as an MD5 hash, never in plain text.
Contact    : optional; phone number (digits, +, -, spaces, parentheses) or e-mail address.
Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
Title      : 1-30 characters.    Author: 1-20 characters.
Category   : optional, 1-10 characters.    Publisher: optional, 1-30 characters.
Dates      : YYYY-MM-DD, for example 2024-03-15.
Stock      : whole number, 0 or more.
Import file: a .json or .csv file path (e.g. evaluation/test_users.json).
"""

FUNCTIONS = """
Regular users : borrow books, return books, reserve books (queue), cancel reservations,
                view personal borrowing history, search books, view book status.
Administrators: user management (add, list, view, update, delete, change privilege),
                book management (add, update, delete, search, status),
                circulation management (active loans, overdue loans, reservation queues,
                borrow/return on behalf of a user), system statistics and charts,
                data management (export/import users and books, backup and restore),
                plus all regular user functions and the system log viewer.
"""

SHORTCUTS = """
Every menu accepts the option number or its shortcut letter.
  b        back to the previous menu
  q        quit the program from any menu
  ?        show the shortcut keys of the current menu
  /back    cancel the current form (also /cancel)
  Enter    keep the current value when updating a record
  -        clear an optional field when updating a record
"""

RULES = """
Loan limit          : at most 5 books on loan per user.
Loan period         : 30 days; loans past the due date are shown as Overdue.
Stock               : borrowing reduces the available copies by 1; returning restores 1.
Reservations        : possible only when no free copy exists; queue numbers are first-come,
                      first-served. A returned book goes to the first person in the queue.
Low stock           : books with fewer than 3 available copies appear in system statistics.
Default admin       : ID 'admin' (change the password after the first login).
"""


class HelpMenu:
    """Multi-option help screen."""

    def __init__(self):
        self.menu = Menu("HELP CENTRE", [
            MenuItem("Input format instructions", lambda: self._show("Input formats", INPUT_FORMATS)),
            MenuItem("Function descriptions", lambda: self._show("Function descriptions", FUNCTIONS), "f"),
            MenuItem("Shortcut keys", lambda: self._show("Shortcut keys", SHORTCUTS), "s"),
            MenuItem("Borrowing and reservation rules", lambda: self._show("Rules", RULES), "r"),
        ])

    @staticmethod
    def _show(title, text):
        print_section(title)
        print(text)

    def run(self):
        self.menu.run()
