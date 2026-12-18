"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import print_table  # noqa: F401  (kept for consistency of imports)
from cli.menu import Menu


def show_quick_help() -> None:
    print("""
--- Quick help ---
  * Enter a number or a shortcut key (shown in brackets) to choose an option.
  * Enter 0 or 'back' to return to the previous menu.
  * Type /cancel at any input prompt to abort the current operation.
  * Critical operations (deletions, restores) ask you to type 'yes' to confirm.
  * Passwords are never displayed and are stored only as MD5 hashes.
""")


def _show_input_formats() -> None:
    print("""
--- Input format instructions ---
  Student ID   : 4-10 letters or digits (e.g. S2024001)
  Name         : 1-20 characters; letters (Chinese or English), spaces, '.', '-', apostrophe
  Password     : 6-32 characters, no spaces (recommended: letters and digits)
  Contact      : optional; phone (digits, spaces, '-', '()', optional leading '+') or email
  Book ID      : 1-30 characters; letters, digits and hyphens (ISBN recommended)
  Book title   : 1-30 characters
  Author       : 1-20 characters
  Category     : optional, 1-10 characters
  Publisher    : optional, 1-30 characters
  Publish date : optional, YYYY-MM-DD (must be a real calendar date)
  Stock        : non-negative integer (e.g. 5)
  Import files : .json (a list of objects) or .csv (header row required)
                 Keys are case-insensitive, e.g. BookName, BookId, Auth, Category,
                 Publisher, PublishTime, NumStorage (or title, author, stock, ...)
                 Users: StudentId, Name, Password, tel, IsAdmin
""")


def _show_functions() -> None:
    print("""
--- Function descriptions ---
  Regular users : borrow, return, reserve (queue), cancel reservation,
                  view personal circulation records, search books, book status.
  Administrators: everything above, plus user management (register, list, view,
                  update, delete, change privileges), book management (add, list,
                  search, status, update, delete), circulation management (lend or
                  return on behalf of a student, active loans and overdue list),
                  system statistics (overview, low stock, circulation frequency,
                  PNG charts) and data management (CSV/JSON import and export,
                  database backup and restore).
  Automatic backups run in the background once per day into data/backup.
  Logs are written to logs/system.log.
""")


def _show_shortcuts() -> None:
    print("""
--- Shortcut keys and navigation ---
  Main menu       : l = log in, r = register, i = system info, h = help, q = exit
  Admin menu      : u = users, b = books, c = circulation, s = statistics,
                    d = data, f = regular user functions
  User menu       : b = borrow, r = return, v = reserve, x = cancel reservation,
                    q = query
  Any menu        : ? = quick help, 0 or 'back' = previous menu
  Any prompt      : /cancel = abort the operation
""")


def _show_rules() -> None:
    print("""
--- Business rules ---
  * Borrowing limit: 3 books for regular users, 5 books for administrators.
  * Loan period: 30 days. Overdue items are flagged in listings.
  * Duplicate loans of the same book by the same user are not allowed.
  * A book with no available copies can be reserved; reservations form a
    first-come-first-served queue and cannot exceed the stock quantity.
  * When a copy is returned, the first person in the queue is notified and may
    borrow it.
  * Books with fewer than 3 available copies appear in the low-stock report.
  * Books with active loans or reservations cannot be deleted.
""")


def run_help_menu() -> None:
    Menu(
        "HELP",
        [
            ("1", "i", "Input format instructions", _show_input_formats),
            ("2", "f", "Function descriptions", _show_functions),
            ("3", "s", "Shortcut keys and navigation", _show_shortcuts),
            ("4", "r", "Business rules", _show_rules),
        ],
    ).run()
