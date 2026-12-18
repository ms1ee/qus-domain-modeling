"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import Menu, MenuItem, pause

INPUT_FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
-------------------------
Student ID : 4-15 characters, letters and digits only (e.g. 2024001).
Name       : 1-20 characters; Chinese characters, letters, spaces, '.', '-', "'".
Password   : 6-20 characters, no spaces. Stored as an MD5 hash.
Contact    : Optional; phone number (e.g. +86 13800000000) or e-mail address.
Book ID    : 1-30 characters; letters, digits, '-', '_', '.'. ISBN recommended.
Book title : 1-30 characters.
Author     : 1-20 characters.
Category   : Optional, 1-10 characters (e.g. Science).
Publisher  : Optional, 1-30 characters.
Pub. date  : Optional; format YYYY-MM-DD (the date must exist).
Stock      : Non-negative whole number.
Import file: .json (list of book/user objects) or .csv with a header row.
             Accepted keys include BookName/title, BookId/isbn, Auth/author,
             Category, Publisher, PublishTime, NumStorage/stock (books) and
             StudentId, Name, Password, tel, IsAdmin (users).
Type 'cancel' at any prompt to abandon the current action.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
---------------------
Regular users
  - Borrow a book    : Borrow an available copy (limit: 5 books at a time).
  - Return a book    : Return a book you have on loan; the reservation queue is notified.
  - Reserve a book   : Join the queue for a book that is out of stock.
  - Cancel a reserve : Leave the reservation queue.
  - Search books     : Fuzzy title search, or exact author / category / book ID / publisher.
  - My history       : Current loans, reservations and past returns.
  - Book status      : Details and circulation status of one book.

Administrators (all regular functions plus)
  - User management  : Register, list, view, update, change role, delete users.
  - Book management  : Add, update, delete (with confirmation) and search books.
  - Circulation      : View active loans and reservation queues; borrow/return for users.
  - Statistics       : Totals, active loans, reservations, low-stock books, circulation ranking.
  - Charts           : Bar and pie charts saved as PNG in data/charts.
  - Data             : Export users (CSV) and books (JSON/CSV); import books or users (JSON/CSV).
  - Backup           : Create, list and restore database backups (data/backup).

Loan period is 30 days. Administrators may borrow up to 10 books.
Low stock means fewer than 3 copies in total.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS
-------------
Every menu option can be selected by its number or its shortcut letter.
  0 or the back shortcut : Return to the previous menu (Exit in the main menu).
  ?                      : Show help from any main, user, admin or book menu.
  Ctrl+C                 : Exit immediately (the database is left consistent).

Main menu    : l = login, r = register, i = system info, h = help, q = exit
User menu    : b = borrow, r = return, v = reserve, c = cancel reservation,
               s = search, m = my history, t = book status, o = logout
Admin menu   : u = users, k = books, c = circulation, s = statistics, g = charts,
               e = data import/export, p = backup, x = regular user functions, o = logout
Book menu    : a = add, u = update, d = delete, s = search, t = status, l = list, b = back
"""

ROLE_HELP = """
ROLES AND PERMISSIONS
---------------------
Regular user : borrow, return, reserve and query (search, history, status).
Administrator: all regular user functions plus user management, book management,
               circulation management, system statistics, data import/export and backup.
Permissions are checked before each menu is opened and before each operation.
"""


def _show(text):
    print(text)
    pause()


def show_help_menu():
    menu = Menu(
        "Help Information",
        [
            MenuItem("1", "i", "Input format instructions", lambda: _show(INPUT_FORMAT_HELP)),
            MenuItem("2", "f", "Function descriptions", lambda: _show(FUNCTION_HELP)),
            MenuItem("3", "k", "Shortcut keys", lambda: _show(SHORTCUT_HELP)),
            MenuItem("4", "p", "Roles and permissions", lambda: _show(ROLE_HELP)),
        ],
        back_label="Back",
        back_shortcut="b",
    )
    menu.run()
