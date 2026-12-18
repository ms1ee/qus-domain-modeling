"""Help screens: input formats, function descriptions and shortcut keys."""

INPUT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 4-10 letters or digits (no spaces or symbols).
  Name       : 1-20 characters; letters (English or Chinese), digits, spaces, '.', '-', apostrophe.
  Password   : 6-20 characters; no leading or trailing spaces. Hidden while typing.
  Contact    : Optional; phone number (digits, +, -, spaces, parentheses) or e-mail, max 30 chars.
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended). Must be unique.
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : Optional, max 10 characters.  Publisher: Optional, max 30 characters.
  Pub. date  : Optional; YYYY-MM-DD and must be a real calendar date (e.g. 2023-09-01).
  Stock      : Whole number, 0 or greater.
  Files      : Import files must be .json or .csv (UTF-8). JSON may be a list or {"books": [...]}.
  Cancel     : Type ! at most prompts to cancel the current operation.
  Skip       : Press Enter at optional prompts to keep the current value or leave it empty.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Login / Register : Sign in with your student ID, or create a regular reader account.
  Borrow           : Borrow an available book. Limits: 5 books for users, 10 for administrators.
                     Each loan lasts 30 days. Duplicate loans of the same book are refused.
  Return           : Return a book you borrowed; stock is restored and the next reserver is shown.
  Reserve          : Queue for a book that has no copies left. Queue positions are first come, first served.
  Query            : Search books by title, author, category, ID or publisher; view book status;
                     view your current loans, reservations and borrowing history.
  User management  : (Admin) List, view, update, change role of, or delete user accounts.
  Book management  : (Admin) Add, update, delete, search and inspect books.
  Circulation      : (Admin) View active, overdue and reserved loans; borrow or return on behalf of a user.
  Statistics       : (Admin) Overview, circulation frequency, low-stock list and PNG charts in data/charts.
  Data             : (Admin) Export users (CSV) and books (JSON); import users/books from JSON or CSV;
                     back up and restore the database (data/backup).
  System info      : Show database mode, connection status and table structures.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS AND NAVIGATION
  Numbers    : Type the option number shown in the menu, e.g. 2.
  Shortcuts  : Type the letter shown in brackets, e.g. b for Borrow in the user menu.
  0          : Go back one level (or log out from the top menu of a session).
  h          : Show this help from any menu.
  !          : Cancel the current input prompt.
  Ctrl+C     : Stop the program immediately (data already committed is kept).
"""

TOPICS = {
    "1": ("Input format instructions", INPUT_HELP),
    "2": ("Function descriptions", FUNCTION_HELP),
    "3": ("Shortcut keys and navigation", SHORTCUT_HELP),
}


def show_help():
    while True:
        print("\nHELP TOPICS")
        for key, (title, _) in TOPICS.items():
            print(f"  {key}. {title}")
        print("  0. Back")
        choice = input("Choose a help topic: ").strip()
        if choice == "0":
            return
        if choice in TOPICS:
            print(TOPICS[choice][1])
        else:
            print("Unknown help topic.")
