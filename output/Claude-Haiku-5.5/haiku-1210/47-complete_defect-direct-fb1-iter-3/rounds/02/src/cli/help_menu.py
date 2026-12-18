"""Help information: input formats, function descriptions and shortcut keys."""
from cli.helpers import MenuBack, print_error, print_header, read_input

INPUT_HELP = """
Input format instructions:
  Student ID : 1-20 letters or digits only (e.g. 2024001). No spaces or symbols.
  Name       : 1-20 characters; Chinese or English letters, spaces, dots, apostrophes, hyphens.
  Password   : 1-64 characters; must not be empty. Stored as an MD5 hash.
  Contact    : Optional; phone number (e.g. +86 13800000000) or e-mail, max 30 characters.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Book title : 1-30 characters.  Author: 1-20 characters.
  Category   : Optional, 1-10 characters.  Publisher: Optional, 1-30 characters.
  Date       : YYYY-MM-DD (e.g. 2023-09-01).
  Stock      : Non-negative whole number (e.g. 5).
  At any prompt type /back to cancel the current operation.
"""

FUNCTION_HELP = """
Function descriptions:
  Main menu     : Login, register a new account, view system information, help, exit.
  Regular users : Borrow (a), return (r), reserve (v), cancel reservation (c),
                  search books (s), my circulation records (m), book status (k).
                  Borrow limit: 5 books. Loan period: 30 days.
  Administrators: User management (u), book management (k), circulation management (c),
                  system statistics and charts (s), data import/export and backup (d),
                  regular user functions (r).
  Reservations  : When no copy is free, you can reserve a book and get a queue number.
                  When a copy is returned, the first reader in the queue is notified.
  Charts        : Saved as PNG files in data/charts.
  Backups       : Saved in data/backup; automatic backup runs periodically.
  Logs          : Key operations and errors are recorded in logs/system.log.
"""

SHORTCUT_HELP = """
Shortcut keys:
  Any menu  : enter the option number OR its shortcut letter shown in brackets.
  h         : open this help center.
  b         : go back to the previous menu.
  q         : quit the program.
  /back     : cancel the current prompt and return to the menu.
  Main menu : l = login, r = register, i = system information, x = exit.
  User menu : a = borrow, r = return, v = reserve, c = cancel reservation,
              s = search, m = my records, k = book status.
  Admin menu: u = users, k = books, c = circulation, s = statistics,
              d = data & backup, r = regular user functions.
"""

RULES_HELP = """
Business rules:
  - Borrow only when a copy is available (not reserved for another queued reader).
  - Maximum 5 books on loan per user.
  - Loans are due 30 days after the borrow date; overdue loans are flagged.
  - Reservations are first-come, first-served and limited to the number of copies.
  - Books with fewer than 3 copies are listed as insufficient stock in statistics.
  - Users with books on loan cannot be deleted; the last administrator cannot be removed.
"""

TOPICS = {
    "1": ("Input format instructions", INPUT_HELP),
    "2": ("Function descriptions", FUNCTION_HELP),
    "3": ("Shortcut keys", SHORTCUT_HELP),
    "4": ("Business rules", RULES_HELP),
}


def show_help():
    """Interactive help center. Returns when the user goes back."""
    while True:
        print_header("Help Center")
        for key, (label, _) in TOPICS.items():
            print(f"  {key}. {label}")
        print("  b. Back")
        try:
            choice = read_input("Select help topic: ").lower()
        except MenuBack:
            return
        if choice == "b":
            return
        if choice not in TOPICS:
            print_error("Invalid topic. Please try again.")
            continue
        print(TOPICS[choice][1])
        try:
            read_input("Press Enter to continue...")
        except MenuBack:
            return
