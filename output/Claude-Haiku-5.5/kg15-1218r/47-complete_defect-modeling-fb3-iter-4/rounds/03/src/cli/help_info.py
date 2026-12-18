"""Help information: input formats, function descriptions, shortcuts and business rules."""

from cli.input_utils import CancelOperation, read_input

INPUT_FORMATS = """
Input format instructions
  Student ID : letters and digits only, 1-20 characters, no spaces or symbols.
  Name       : Chinese or English letters, 1-20 characters.
  Password   : 1-64 characters, cannot be empty; stored as an MD5 hash.
  Contact    : optional; phone number (digits, + - ( ) allowed) or e-mail, up to 30 characters.
  Book ID    : letters, digits and hyphens (ISBN style), 1-30 characters, unique.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Dates      : YYYY-MM-DD (for example 2024-03-15).
  Stock      : non-negative whole number.
  Enter '!' at any prompt to cancel the current operation.
"""

FUNCTIONS = """
Function descriptions
  Login / Register : sign in with student ID and password, or create a regular account.
  Borrow           : borrow an available copy (max 5 books at a time, 30-day loan period).
  Return           : return a book you have on loan; the reservation queue is updated.
  Reserve          : join the queue for a book that has no free copies.
  Cancel reserve   : leave the reservation queue.
  Search           : combine conditions: title (partial), author, category, book ID, publisher.
  History          : view books currently on loan, returned books and reservations.
  Book status      : view book details, loans and queue length.
  Administrator    : user management, book management, circulation, statistics,
                     data import/export, backup and restore.
"""

SHORTCUTS = """
Shortcut keys
  0 or b : go back / log out
  q      : exit the system (main menu only)
  h      : open help
  !      : cancel the current input or operation
  Letter shortcuts shown in brackets next to each option, e.g. [l] = login.
"""

BUSINESS_RULES = """
Business rules
  - A user may have at most 5 books on loan at the same time.
  - A book cannot be borrowed twice by the same user at once.
  - Loan period is 30 days; loans older than that are shown as Overdue.
  - Reservations are only accepted when no copy is free; the queue is first-come, first-served.
  - Reservations cannot exceed the stock quantity.
  - Books with fewer than 3 copies appear in the low-stock list.
  - Books or users with active loans/reservations cannot be deleted.
"""

TOPICS = {
    "1": ("Input format instructions", INPUT_FORMATS),
    "2": ("Function descriptions", FUNCTIONS),
    "3": ("Shortcut keys", SHORTCUTS),
    "4": ("Business rules", BUSINESS_RULES),
}


def show_help_menu():
    """Interactive help center with several topics."""
    while True:
        print()
        print("=" * 60)
        print(" HELP CENTER")
        print("-" * 60)
        for key, (title, _) in TOPICS.items():
            print(f"  {key}. {title}")
        print("  0. Back")
        print("=" * 60)
        try:
            choice = read_input("Select a help topic: ")
        except CancelOperation:
            return
        if choice in ("0", "b", ""):
            return
        if choice in TOPICS:
            print(TOPICS[choice][1])
        else:
            print("Invalid topic. Please try again.")
