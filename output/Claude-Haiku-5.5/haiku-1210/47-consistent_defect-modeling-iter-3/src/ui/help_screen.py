"""Help information: input formats, function descriptions and shortcut keys."""
from ui.console import MenuItem, print_title, run_menu

INPUT_FORMAT_TEXT = """\
Student ID : 1-20 characters, letters and digits only.
Name       : 1-20 characters; Chinese characters, English letters, spaces, dots,
             apostrophes or hyphens.
Password   : 6-40 characters (stored as an MD5 hash, never in plain text).
Contact    : optional, up to 30 characters; phone number or e-mail address.
Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
Title      : 1-30 characters.   Author: 1-20 characters.
Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
Date       : optional, YYYY-MM-DD (must be a real calendar date).
Stock      : non-negative whole number.
Special characters such as < > { } | \\ ^ ` ; are rejected in text fields."""

FUNCTION_TEXT = """\
Regular users : borrow books, return books, reserve out-of-stock books,
                view their own loan history and reservations, search and
                query book status.
Administrators: user management (CRUD, privilege levels), book management
                (CRUD, search, status), circulation management (including
                overdue list), system statistics and PNG charts, data
                management (backup/restore, JSON/CSV import and export).
Borrowing rules: at most 2 copies of the same book per user; regular users
                may hold up to 5 books, administrators up to 10. Loan period
                is 30 days. Books with 0 stock are placed in a reservation
                queue (first come, first served)."""

SHORTCUT_TEXT = """\
Every menu item can be selected by its number or by the letter in brackets.
  0 or b : back to the previous menu
  m      : main menu (ends the current session)
  h      : show shortcut keys
  !      : cancel the current input and go back
  ?      : help (main menu)"""

BORROW_TEXT = """\
1. Enter the student ID of the borrower (regular users borrow for themselves).
2. Enter the book ID. Stock must be greater than 0.
3. A third copy of the same book is refused.
4. The borrowing limit is enforced; return books to free up slots.
5. Return the book with the Return option; the stock is updated automatically.
6. If a book is out of stock, use Reserve to join the queue."""


def _show(title, text):
    print_title(title)
    print(text)
    input("\n  Press Enter to return...")


def show_help():
    run_menu(
        "HELP",
        [
            MenuItem("1", "i", "Input format instructions",
                     lambda: _show("INPUT FORMAT", INPUT_FORMAT_TEXT)),
            MenuItem("2", "f", "Function descriptions",
                     lambda: _show("FUNCTION DESCRIPTIONS", FUNCTION_TEXT)),
            MenuItem("3", "k", "Shortcut keys",
                     lambda: _show("SHORTCUT KEYS", SHORTCUT_TEXT)),
            MenuItem("4", "w", "How to borrow, return and reserve",
                     lambda: _show("BORROWING GUIDE", BORROW_TEXT)),
        ],
        back_label="Back to main menu",
    )
