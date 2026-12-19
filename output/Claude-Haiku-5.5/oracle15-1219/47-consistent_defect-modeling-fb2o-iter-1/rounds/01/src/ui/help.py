"""Help texts and the help menu."""
from ui.console import Menu, MenuItem, pause

HELP_MAIN = """
Main menu
  1 / l  Log in with your student ID and password.
  2 / r  Register a new regular user account.
  3 / i  Show system information and database status.
  4 / h  Open the help menu.
  0 / q  Exit the system.
A default administrator account exists on first run: ID 'admin', password 'admin123'.
Change that password after your first login.
"""

HELP_INPUT_FORMATS = """
Input format instructions
  Student ID : 1-30 characters, letters and digits only (no spaces or symbols).
  Password   : 6-40 characters. Input is hidden while typing.
  Name       : 1-20 characters; Chinese or English letters, spaces, '.', ''' and '-'.
  Contact    : optional; phone number (digits, +, -, spaces, brackets) or email address.
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
               The same book ID cannot be registered twice.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  Date       : YYYY-MM-DD (the date must exist, e.g. 2024-02-29).
  Stock      : non-negative whole number.
  Import/export files: .json (list of records) or .csv (header row with field names).
Type /b at any prompt to cancel the current operation.
"""

HELP_FUNCTIONS = """
Function descriptions
  Borrow      : up to 5 books for regular users, 10 for administrators; max 2 copies of
                the same book; loan period 30 days.
  Return      : returns the copy, restores stock and processes the reservation queue.
  Reserve     : joins a first-come queue for a book that is currently out of stock.
  Search      : fuzzy title search plus exact author, category, publisher or book ID.
  Book status : shows book details, current loans and the reservation queue.
  Admin       : user management, book CRUD, circulation oversight, statistics and charts,
                backup/restore and data import/export.
Regular users can only operate on their own student ID.
"""

HELP_SHORTCUTS = """
Shortcut keys
  Every menu entry can be chosen by its number or by its shortcut letter.
  0 : back to the previous menu (or exit from the main menu)
  ? : show help for the current menu
  /b: cancel the current input prompt
Examples: 'b' borrows a book in the user menu, 'd' deletes a book in the book menu.
"""

HELP_BOOK = """
Book menu
  Admins can add, update, delete, import and export books.
  Deleting a book requires confirmation and is only possible without circulation records.
  Update: press Enter to keep a value; type '-' to clear an optional field.
"""

HELP_USER = """
Borrowing and query menu
  Borrow / Return / Reserve / Cancel reservation apply to your own student ID.
  Use 'm' to view borrowed items (with due dates), reservations and returned history.
"""

HELP_ADMIN = """
Administrator menu
  Use the numbered sections for user management, book management, circulation,
  statistics, data management and regular user functions.
  Choose 0 to log out and return to the main menu.
"""


def _show(text):
    print(text)
    pause()


def show_help_menu():
    """Display the help menu with three help categories."""
    menu = Menu("HELP", [
        MenuItem("1", "i", "Input format instructions", lambda: _show(HELP_INPUT_FORMATS)),
        MenuItem("2", "f", "Function descriptions", lambda: _show(HELP_FUNCTIONS)),
        MenuItem("3", "k", "Shortcut key prompts", lambda: _show(HELP_SHORTCUTS)),
    ], back_label="Back to main menu", help_text=HELP_SHORTCUTS)
    menu.run()
