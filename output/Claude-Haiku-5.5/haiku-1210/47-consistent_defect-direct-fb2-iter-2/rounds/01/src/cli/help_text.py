"""Static help text for the command-line interface."""


def show_input_formats():
    print("""
INPUT FORMAT INSTRUCTIONS
  Student ID   : 1-20 letters or digits, no spaces or symbols (e.g. 20230001)
  Name         : 1-20 characters (letters, Chinese characters and spaces allowed)
  Password     : 6-40 characters, cannot be empty
  Contact      : optional, up to 30 characters; phone number or e-mail address
  Book ID      : 1-30 characters: letters, digits, '-', '_' or '.' (ISBN recommended)
  Book title   : 1-30 characters
  Author       : 1-20 characters
  Category     : optional, up to 10 characters
  Publisher    : optional, up to 30 characters
  Publish date : optional, YYYY-MM-DD (e.g. 2021-09-30); must be a real date
  Quantity     : non-negative whole number (e.g. 0, 3, 12)
  Quotes, semicolons, backslashes and angle brackets are not accepted in text fields.
  Type /cancel at any prompt to abort the current operation.
""")


def show_function_help():
    print("""
FUNCTION DESCRIPTIONS
  Regular users (after login):
    Borrow      - borrow a book (max 2 copies of the same title, 5 books in total)
    Return      - return a borrowed book; the reservation queue is notified
    Reserve     - join the reservation queue when a book is out of stock
    Query       - search books (title, author, category, ID, publisher), view status
    History     - view currently borrowed books, past loans and reservations
  Administrators (after login):
    User management       - list, search, register, update, grant/revoke admin, delete users
    Book management       - add, update, delete and search books
    Circulation           - view loans, overdue items and reservation queues; act for users
    System statistics     - totals, low-stock books, circulation frequency, PNG charts
    Data management       - export users (CSV) and books (JSON), import JSON/CSV, backup/restore
  Loans last 30 days. Administrators may hold up to 10 books at once.
""")


def show_shortcut_help():
    print("""
SHORTCUT KEYS AND NAVIGATION
  Each menu item can be chosen by its number or by the letter shown in brackets.
  0 or the back letter (shown as [b] or [q] or [x]) returns to the previous menu.
  ?  shows this shortcut help inside any menu.
  Main menu:   l Login   r Register   i System information   h Help   q Exit
  User menu:   b Borrow  r Return     v Reserve   s Query books   h History   x Logout
  Admin menu:  u Users   k Books      c Circulation   t Statistics   d Data   f User functions   x Logout
  Confirmations: type 'yes' to confirm destructive operations (delete, restore).
""")
