"""Help texts and the help menu."""
from ui.console import Menu, MenuItem, pause, print_title

MAIN_HELP = """
Main menu:
  1 / L  User login           - log in with student ID and password.
  2 / R  User registration    - create a regular user account.
  3 / I  System information   - database status and file locations.
  4 / H  Help information     - this help center.
  0 / X  Exit system          - close the program.
Press ? at any menu for help. Type /cancel at most prompts to abort.
"""

USER_HELP = """
Regular user menu:
  Borrow (B)          - borrow an available book (max 5 books at a time, no duplicates).
  Return (R)          - return a book you borrowed; stock is restored automatically.
  Reserve (V)         - join the reservation queue for a book that is out of stock.
  Search (S)          - search by title (fuzzy), author, category, book ID or publisher.
  Book status (T)     - view details and current loans/queue of a book.
  History (M)         - view your current loans, reservations and past returns.
  Cancel reservation (W) - leave a reservation queue.
  Logout (0 / O)      - return to the main menu.
"""

ADMIN_HELP = """
Administrator menu:
  User management (U)        - add, list, view, modify, change permissions, delete users.
  Book management (K)        - add, modify, delete, search, status, import and export books.
  Circulation management (C) - active loans, overdue list, reservation queues, borrow/return/
                               reserve-cancel on behalf of a user.
  System statistics (S)      - overview, circulation frequency, chart generation (PNG).
  Data management (D)        - export users/books, import data, backup, restore, cleanup.
  Regular user functions (P) - the regular user menu (borrow, return, reserve, query).
  Logout (0 / O)             - return to the main menu.
Deleting books and users always asks for confirmation.
"""

FORMAT_HELP = """
Input format instructions:
  Student ID : 1-20 letters or digits, no special characters (e.g. 20240001).
  Name       : 1-20 characters, Chinese or English letters, spaces, dots, hyphens.
  Password   : 6-32 characters, no spaces (stored as an MD5 hash).
  Contact    : optional phone number (e.g. +86 13800138000) or email, up to 30 characters.
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended); must be unique.
  Title      : 1-30 characters; Author: 1-20; Category: 1-10; Publisher: 1-30.
  Pub. date  : YYYY-MM-DD (validated as a real calendar date), optional.
  Stock      : non-negative integer.
  Import/export files: JSON (list of objects) or CSV with a header row.
    Book fields : BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage
    User fields : StudentId, Name, Password, tel, IsAdmin (0/1)
  Illegal characters in free text: < > " ' ; \\ `
"""

FUNCTION_HELP = """
Function descriptions:
  Borrow      : requires login; checks identity, stock, duplicate loans and the limit.
  Return      : marks the loan as returned, restores stock and notifies the next queued user.
  Reserve     : allowed only when all copies are on loan; queue number is shown on success.
  Overdue     : loans older than 30 days are flagged as overdue.
  Backups     : stored in data/backup as library_backup_*.db; an automatic backup runs daily.
  Charts      : PNG charts are saved to data/charts.
  Logs        : operations and errors are written to logs/system.log.
Default administrator account: student ID 'admin' with password 'admin123'.
Change this password after the first login.
"""

SHORTCUT_HELP = """
Shortcut keys:
  Type the menu number or the letter shown in brackets, e.g. 'b' for Borrow.
  '?' shows help for the current menu; '0' goes back (or logs out in user menus).
  Shortcut letters are case-insensitive. '/cancel' aborts any input prompt.
"""


def _show(text):
    print_title("HELP")
    print(text)
    pause()


def show_help_menu():
    menu = Menu(
        "HELP CENTER",
        [
            MenuItem("1", "f", "Input format instructions", lambda: _show(FORMAT_HELP)),
            MenuItem("2", "d", "Function descriptions", lambda: _show(FUNCTION_HELP)),
            MenuItem("3", "k", "Shortcut key prompts", lambda: _show(SHORTCUT_HELP)),
            MenuItem("4", "m", "Main menu overview", lambda: _show(MAIN_HELP)),
        ],
        help_text=SHORTCUT_HELP,
    )
    return menu.run()
