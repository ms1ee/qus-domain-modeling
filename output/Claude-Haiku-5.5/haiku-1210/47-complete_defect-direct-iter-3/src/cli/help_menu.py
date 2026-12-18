"""Help centre: input formats, function descriptions, shortcut keys and business rules."""
from cli.console import choose, pause

FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : letters and digits only, 1-20 characters, no spaces or symbols.
  Name       : 1-20 characters; letters (Chinese or English), digits, spaces, '.', '-', "'".
  Password   : not empty, at most 64 characters (MD5-hashed before storage).
  Contact    : optional, up to 30 characters; phone number or e-mail address.
  Book ID    : 1-30 characters; ISBN recommended; letters, digits, '-', '_', '.'.
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, up to 10 characters.  Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (for example 2024-03-15).
  Stock      : a non-negative whole number.
  Characters < > ; " ` and backslash are rejected in text fields.
  Type 0 at most prompts to cancel the current operation.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Regular users : borrow, return, reserve (queue when out of stock), cancel a reservation,
                  search books, check book status, view their circulation history.
  Administrators: user management (CRUD, roles), book management (add, update, delete, list),
                  circulation management (active loans, overdue loans, reservation queues),
                  system statistics and charts, data import/export (CSV/JSON), backup and restore.
  The default administrator account is 'admin'. Change its password after the first login.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS
  Type the menu number or the letter shown in brackets, e.g. 'b' for borrow.
  0 or q : go back to the previous menu (logs out from the user/admin menus).
  h      : open this help centre from any menu.
  Ctrl+C : exit the program at any time.
"""

RULES_HELP = """
BUSINESS RULES
  Borrow limit   : each user may hold at most 5 books at once.
  Loan period    : 30 days; loans past the due date are shown as overdue.
  Stock          : borrowing reduces stock by 1; returning increases it by 1.
  Reservations   : only for books with no available copies; first come, first served (max 5 in queue).
  Returns        : the next reader in the queue is notified automatically.
  Low stock      : books with fewer than 3 copies are listed in system statistics.
  Deletion       : books with active loans and users with books on loan cannot be deleted.
"""

TOPICS = {
    "formats": FORMAT_HELP,
    "functions": FUNCTION_HELP,
    "shortcuts": SHORTCUT_HELP,
    "rules": RULES_HELP,
}


def show_help_menu():
    while True:
        choice = choose(
            "HELP CENTRE",
            [
                ("f", "Input format instructions", "formats"),
                ("n", "Function descriptions", "functions"),
                ("k", "Shortcut keys", "shortcuts"),
                ("r", "Business rules", "rules"),
            ],
        )
        if choice is None:
            return
        print(TOPICS[choice])
        pause()
