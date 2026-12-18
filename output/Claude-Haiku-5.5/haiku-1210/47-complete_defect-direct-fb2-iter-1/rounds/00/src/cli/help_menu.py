"""Help information screens."""
from cli.console import pause, show_menu

HELP_OPTIONS = [
    ("input", "i", "Input format instructions"),
    ("functions", "f", "Function descriptions"),
    ("shortcuts", "s", "Shortcut keys and navigation"),
    ("accounts", "a", "Roles, permissions and default account"),
]

HELP_TEXT = {
    "input": """
  Student ID : letters and digits only, 1-20 characters (no spaces or symbols).
  Name       : 1-20 characters; letters (Chinese or English), digits, spaces, '.', '-'.
  Password   : cannot be empty; up to 64 characters. Stored as an MD5 hash.
  Contact    : optional; a phone number (e.g. +1 555 0100) or an e-mail address.
  Book ID    : 1-30 characters; letters, digits, '-' and '_' (ISBN recommended).
  Title      : 1-30 characters.   Author : 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher : optional, up to 30 characters.
  Dates      : YYYY-MM-DD (for example 2024-09-15).
  Quantities : non-negative whole numbers.
  Import files: JSON (a list of records) or CSV (header row). Field names are
                case-insensitive, e.g. StudentId/Name/Password/IsAdmin/tel or
                BookName/BookId/Auth/Category/Publisher/PublishTime/NumStorage.
""",
    "functions": """
  Borrow       : borrow a copy if it is in stock (max 5 active loans, 30-day loan period).
  Return       : return a borrowed copy; stock increases and the reservation queue advances.
  Reserve      : join the queue for an out-of-stock book; you receive a queue number.
  Search       : fuzzy title search and exact author/category/book ID/publisher filters.
  Book status  : book details, current loans with due dates and the reservation queue.
  Records      : your borrowed items (with overdue flags), reservations and history.
  Administrator: user management, book management, circulation, statistics and charts,
                 backup/restore, import/export and system logs.
""",
    "shortcuts": """
  - Each menu option has a number and a shortcut letter; either can be typed.
  - 0 or q returns to the previous menu (or exits from the main menu).
  - Type !cancel at any prompt to abort the current operation.
  - Critical actions (deleting books or users, restoring backups) ask for confirmation.
  - Press Enter to skip optional fields; during updates Enter keeps the current value.
""",
    "accounts": """
  - Regular users: borrow, return, reserve, cancel reservations, search and view records.
  - Administrators: everything above plus user, book, circulation, statistics and data menus.
  - The default administrator account is student ID 'admin'. Change its password after
    the first login (Administrator > Regular user functions > Change my password).
""",
}


def run_help_menu():
    """Show the help topics menu until the user goes back."""
    while True:
        choice = show_menu("HELP CENTER", HELP_OPTIONS, back_label="Back")
        if choice == "back":
            return
        print(HELP_TEXT.get(choice, ""))
        pause()
