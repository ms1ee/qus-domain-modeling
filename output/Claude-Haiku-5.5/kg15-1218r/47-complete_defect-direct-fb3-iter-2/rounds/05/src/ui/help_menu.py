"""Help information: input formats, function descriptions and shortcut keys."""

from ui.console import Menu, MenuItem, pause

INPUT_HELP = """\
Student ID : 1-20 letters or digits only (no spaces or special characters).
Name       : 1-20 characters; Chinese characters, letters, spaces, '.', ''' and '-'.
Password   : required, up to 64 characters. Typed input is hidden.
Contact    : optional; phone number (e.g. +1 555-1234) or email (name@example.com).
Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
Title      : 1-30 characters. Author: 1-20. Publisher: optional, up to 30.
Category   : optional, up to 10 characters.
Dates      : YYYY-MM-DD (for example 2024-05-31). Must be a real calendar date.
Quantities : whole numbers from 0 to 999999.
Cancel     : type /cancel at any prompt to abandon the current operation."""

FUNCTION_HELP = """\
Regular users:
  Borrow      - borrow a book if a copy is available and your limit (5 books) is not reached.
  Return      - return a book you have on loan; the next reservation is served automatically.
  Reserve     - join the queue for a book that is out of stock (queue size = stock quantity).
  Cancel      - cancel your reservation.
  Search      - find books by title (partial), author, category, book ID or publisher.
  Book status - view a book's details, current loans and reservation queue.
  History     - view your borrowed, overdue, reserved and returned records.

Administrators (in addition to the above):
  User management        - list, view, register, update, change role, delete users.
  Book management        - add, update, delete, search and list books.
  Circulation management - list active loans, overdue loans and reservation queues.
  System statistics      - totals, low-stock books, circulation frequency and PNG charts.
  Data import / export   - export users (CSV) and books (JSON); import users or books (JSON/CSV).
  System tools           - create backups, restore from backup, view the system log.

Loan period: 30 days. Each book's status is shown as Available, Borrowed or Overdue."""

SHORTCUT_HELP = """\
Global shortcuts:
  h        - open the help center (from any menu without a help item)
  0 / back - return to the previous menu (main menu: exit the system)
  /cancel  - cancel the current input prompt

Menu shortcuts: each option shows its letter, e.g. (shortcut: b).
  You may type the shortcut letter or the option number.
  Confirmation prompts accept 'yes' to proceed; anything else cancels."""

NAVIGATION_HELP = """\
Menu structure:
  Main menu -> Administrator menu -> Book management / User management / ...
  Main menu -> Regular user menu  -> Borrow / Return / Reserve / ...

Tips:
  - Log in with your Student ID and password. Passwords are stored as MD5 hashes.
  - Critical actions (deleting books or users, changing roles, restoring backups) ask for confirmation.
  - Activity is recorded in logs/system.log. Charts are saved in data/charts/.
  - Backups are saved in data/backup/ and created automatically once a day."""


def _show(title, text):
    print()
    print(f"--- {title} ---")
    print(text)
    pause()


def show_help_menu():
    items = [
        MenuItem("i", "Input format instructions", lambda: _show("Input format instructions", INPUT_HELP)),
        MenuItem("f", "Function descriptions", lambda: _show("Function descriptions", FUNCTION_HELP)),
        MenuItem("k", "Shortcut keys", lambda: _show("Shortcut keys", SHORTCUT_HELP)),
        MenuItem("n", "Navigation and general tips", lambda: _show("Navigation and tips", NAVIGATION_HELP)),
    ]
    Menu("HELP CENTER", items, back_label="Back to previous menu").run()
