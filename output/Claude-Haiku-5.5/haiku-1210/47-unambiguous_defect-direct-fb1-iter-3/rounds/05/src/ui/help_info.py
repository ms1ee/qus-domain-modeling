"""Help information for the command-line interface."""

INPUT_FORMATS = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 4-20 characters, letters and digits only (e.g. 2023001 or AB1234).
  Name       : 1-20 characters; letters, digits, spaces, '.', ''' and '-'.
  Password   : 6-20 characters, no control characters. Stored as an MD5 hash.
  Contact    : optional; phone number (e.g. +1 555 123 4567) or email address.
  Book ID    : 1-30 characters; letters, digits, '-', '_' and '.' (ISBN recommended).
  Title      : 1-30 characters.     Author   : 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Publish date: optional, YYYY-MM-DD (must be a real calendar date).
  Stock      : non-negative whole number (e.g. 5).
  Import/export files: .json (list of records) or .csv (header row + records).
"""

FUNCTION_DESCRIPTIONS = """
FUNCTION DESCRIPTIONS
  Regular users:
    Borrow      - borrow an available book (loan period 30 days; max 5 books at a time).
    Return      - return a book you have borrowed; the next reservation holder is notified.
    Reserve     - join the queue for a book that is currently out of stock.
    Cancel      - cancel one of your reservations.
    Search      - find books by title (fuzzy), author, category, book ID or publisher.
    History     - view your borrowed, reserved and returned items.
    Book status - view book details and availability.
  Administrators (in addition to all user functions):
    User management       - list, create, update, delete users; grant/revoke admin rights.
    Book management       - list, search, add, update, delete books (deletion needs confirmation).
    Circulation management - view loans and reservation queues; borrow/return on behalf of users.
    System statistics     - summary, low-stock list (< 3 copies), circulation ranking, PNG charts.
    Data & backup         - export users (CSV) and books (JSON); import users/books (JSON or CSV);
                            create, list and restore database backups.
"""

SHORTCUT_KEYS = """
SHORTCUT KEYS
  Numbers or the shortcut letters shown next to each menu entry select that entry.
  0 or b      - go back to the previous menu (or log out from the top user/admin menu).
  h           - show help from any menu.
  /b          - cancel the current input or operation and return to the menu.
  Ctrl+C      - stop the program immediately.
"""


def show_help_menu():
    """Interactive help with at least three topics."""
    while True:
        print("\nHELP")
        print("  [1] Input format instructions")
        print("  [2] Function descriptions")
        print("  [3] Shortcut keys")
        print("  [0] Back")
        try:
            choice = input("Select a help topic: ").strip().lower()
        except EOFError:
            return
        if choice in ("0", "b", ""):
            return
        if choice == "1":
            print(INPUT_FORMATS)
        elif choice == "2":
            print(FUNCTION_DESCRIPTIONS)
        elif choice == "3":
            print(SHORTCUT_KEYS)
        else:
            print("Invalid help topic.")
