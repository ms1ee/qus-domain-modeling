"""Help information: input formats, function descriptions, shortcut keys and business rules."""

from cli.common import choose, pause, print_header

HELP_OPTIONS = [
    ("i", "Input format instructions"),
    ("f", "Function descriptions"),
    ("s", "Shortcut keys"),
    ("r", "Business rules"),
]

HELP_TEXTS = [
    """Input format instructions:
  Student ID : 1-20 characters, letters and digits only.
  Name       : 1-20 characters, Chinese or English letters, spaces, . ' -
  Password   : 6-40 characters (stored as an MD5 hash).
  Contact    : optional, phone number or e-mail address (max 30 characters).
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters. Author: 1-20. Category: 1-10. Publisher: 1-30.
  Date       : YYYY-MM-DD (the date must exist, e.g. 2024-02-29).
  Stock      : non-negative whole number.
  Type 'cancel' at any prompt to abort the current operation.""",
    """Function descriptions:
  User login        : sign in as a regular user or an administrator.
  Registration      : create a regular user account (student ID, name, password, contact).
  Borrow / Return   : borrow or return one copy of a book (up to 5 books for users, 10 for admins).
  Reserve           : join the queue for a book that is currently out of stock.
  Search            : find books by title (fuzzy), author, category, book ID or publisher.
  Book status       : see stock, current loans (with due dates) and the reservation queue.
  Circulation history: list currently borrowed books, reservations and past returns.
  User management   : (admin) list, register, update, change permissions, delete users.
  Book management   : (admin) add, update, delete, search and list books.
  Statistics        : (admin) totals, low-stock books, circulation ranking and PNG charts.
  Data              : (admin) import/export users and books (JSON/CSV), backup and restore.""",
    """Shortcut keys:
  Enter the menu number or the letter shown in brackets, e.g. 'b' for Borrow.
  0 or x : go back to the previous menu (or exit from the main menu).
  cancel : abort the current prompt.
  Ctrl+C : stop the program safely.""",
    """Business rules:
  - Borrowing requires a registered student ID and at least one copy in stock.
  - A user may hold at most 5 books (administrators: 10) at the same time.
  - A user may borrow at most 2 copies of the same book.
  - Books with no copies available can be reserved; the queue is first-come, first-served.
  - When a book is returned, the first user in the reservation queue is notified.
  - Loans are due after 30 days; overdue loans are flagged.
  - Books with circulation records cannot be deleted; users with active loans cannot be deleted.
  - Deleting books or users requires confirmation.""",
]


def show_help():
    while True:
        idx = choose("HELP INFORMATION", HELP_OPTIONS, back_label="Back to previous menu")
        if idx is None:
            return
        print_header(HELP_OPTIONS[idx][1])
        print(HELP_TEXTS[idx])
        pause()
