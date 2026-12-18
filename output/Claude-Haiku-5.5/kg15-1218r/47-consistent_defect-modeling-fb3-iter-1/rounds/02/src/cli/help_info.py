"""Help screens: input formats, function descriptions and shortcut keys."""
from cli.common import ask, pause, print_title

INPUT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 characters, letters and digits only.
  Name       : 1-20 characters; Chinese characters, English letters, spaces, '-' and '.'.
  Password   : 6-40 characters. Input is hidden while typing.
  Contact    : optional, up to 30 characters (phone number or e-mail address).
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, up to 10 characters.  Publisher: optional, up to 30 characters.
  Date       : YYYY-MM-DD (for example 2024-03-15). The calendar date must exist.
  Stock      : a non-negative whole number.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Login / Register : sign in with student ID and password, or create a new account.
  Borrow           : borrow a book. Stock must be available, you may hold at most 2 copies of
                     the same book, and at most 5 books in total (10 for administrators).
  Return           : return a borrowed book; stock is restored and the reservation queue advances.
  Reserve          : join the queue for a book that has no copies available.
  Search / Status  : find books by title, author, category, book ID or publisher.
  History          : view current loans (with due dates), reservations and returned books.
  User management  : (administrator) list, register, view, update, delete users and change roles.
  Book management  : (administrator) add, update, delete (only without circulation records) books.
  Circulation      : (administrator) process loans on behalf of users, overdue and reservation lists.
  System           : (administrator) statistics, charts, import/export, backup and restore, logs.
"""

SHORTCUT_HELP = """
SHORTCUTS AND NAVIGATION
  Every menu option can be chosen by its number or by its shortcut letter (case-insensitive).
  0       : go back to the previous menu (or log out from the user/administrator menu).
  ?       : show the help screens from any menu.
  /back   : type at any prompt to cancel the current operation.
  Critical actions such as deleting books or users ask for confirmation (y/N).
"""

HELP_TOPICS = {
    "1": ("Input format instructions", INPUT_HELP),
    "2": ("Function descriptions", FUNCTION_HELP),
    "3": ("Shortcut keys and navigation", SHORTCUT_HELP),
}


def show_help_menu() -> None:
    """Interactive help screen with three topics."""
    while True:
        print_title("HELP INFORMATION")
        for key, (label, _) in HELP_TOPICS.items():
            print(f"  [{key}] {label}")
        print("  [0] Back")
        choice = ask("Select a help topic: ")
        if choice in ("", "0", "back"):
            return
        if choice in HELP_TOPICS:
            print(HELP_TOPICS[choice][1])
            pause()
        else:
            print("[Input error] Invalid topic.")
