"""Help information: input formats, function descriptions, shortcut keys and business rules."""
from cli.io_utils import read_line

HELP_TOPICS = [
    ("Input format instructions", """
Input format instructions
  Student ID : 1-20 letters or digits only (no spaces or special characters).
  Name       : 1-20 characters; Chinese and English letters, spaces and . , ' & ( ) - allowed.
  Password   : cannot be empty (up to 64 characters). Passwords are stored as MD5 hashes.
  Contact    : optional, up to 30 characters (phone number or e-mail).
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Book title : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (for example 2024-05-31).
  Quantity   : a non-negative whole number.
  Import     : JSON array of objects or CSV with a header row (e.g. StudentId, Name, Password).
  Export     : users are exported as CSV, books as JSON (password hashes are never exported).
"""),
    ("Function descriptions", """
Function descriptions
  Login / Register : sign in, or create a regular user account (administrators are created by administrators).
  Borrow           : borrow a book; stock decreases by 1. Limit: 5 books per user, 30-day loan period.
  Return           : return a book; stock increases by 1 and the next reservation is assigned automatically.
  Reserve          : join the queue for a book that is out of stock; you receive a queue number.
  Query books      : search by title (partial), author, category, book ID or publisher.
  History          : view your current loans, reservations and past returns (overdue items are flagged).
  Administrators   : user management, book management (add/update/delete with confirmation),
                     circulation overview, statistics with charts (PNG in data/charts),
                     import/export, database backup and restore, and log viewing.
"""),
    ("Shortcut keys", """
Shortcut keys
  Number keys  : select the numbered option (e.g. 1).
  Letter keys  : shortcut shown next to an option (e.g. 'o' for Borrow, 'l' for Login).
  h            : show help from any menu.
  b            : go back to the previous menu (logs out from the user/admin menu).
  q            : quit the system.
  /cancel      : abort the current input or operation at any prompt.
  Ctrl+D       : exit the program at any prompt.
"""),
    ("Business rules", """
Business rules
  - A user can have at most 5 books on loan at the same time.
  - A user cannot borrow the same book twice without returning it first.
  - Borrowing is refused when no copies are available; reserve the book instead.
  - Reservations are only accepted while the book is out of stock and the queue is not longer than the stock.
  - Loans last 30 days; items returned after the due date are flagged as overdue.
  - Books with fewer than 3 copies appear in the low-stock list in system statistics.
  - Books or users with active loans cannot be deleted.
  - The last administrator account cannot be deleted or demoted.
"""),
]


def show_help_index():
    while True:
        print("\n=== Help ===")
        for index, (title, _) in enumerate(HELP_TOPICS, 1):
            print(f"  [{index}] {title}")
        print("  [b] Back")
        choice = read_line("Select a help topic: ").lower()
        if choice in ("b", ""):
            return
        if choice.isdigit() and 1 <= int(choice) <= len(HELP_TOPICS):
            print(HELP_TOPICS[int(choice) - 1][1])
        else:
            print("Invalid option. Please choose a topic number or b.")
