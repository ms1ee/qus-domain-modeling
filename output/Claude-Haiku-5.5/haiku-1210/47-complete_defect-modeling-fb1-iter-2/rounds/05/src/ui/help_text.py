"""Help texts shown by the menu system."""

MAIN_HELP = """
Main menu
  1 / l  Login with your student ID and password.
  2 / r  Register a new regular user account.
  3 / i  Show system information and database status.
  4      Open the help topics.
  5 / x  Exit the system.
  0      Exit the system.
Type h at any menu to see help for that menu.
"""

USER_HELP = """
Regular user menu
  Borrow (b): enter a book ID. You may hold up to 5 books; each loan lasts 30 days.
  Return (t): enter the book ID you are returning.
  Reserve (v): reserve a book that is out of stock. You receive a queue number.
  My records (m): shows current loans, reservations and past history.
  Search (s): search by title (fuzzy), author, category, book ID or publisher.
  Book status (d): shows book details and its current circulation status.
  Contact (c) and Password (p): update your own account details.
  Logout (o): sign out and return to the main menu.
"""

ADMIN_HELP = """
Administrator menu
  User management (u): list, register, view, update, delete users and change roles.
  Book management (b): add, list, search, update, delete books and view stock.
  Circulation (c): active loans, overdue loans, reservation queues, frequency ranking.
  Statistics (s): totals, low-stock books and circulation frequency.
  Data (d): export users (CSV) and books (JSON), import JSON/CSV, backup and restore, charts.
  Regular functions (r): the same functions available to regular users.
  Logout (o): sign out.
"""

USER_MGMT_HELP = """
User management
  Deleting a user requires confirmation and is refused while the user has books on loan.
  Administrator roles cannot be changed for your own account from this menu.
"""

BOOK_HELP = """
Book management
  Stock is the number of copies owned. Available copies are reduced by loans and restored by returns.
  Reducing stock below the number of copies on loan is not allowed.
  Deleting a book requires confirmation and is refused while copies are on loan.
"""

CIRCULATION_HELP = """
Circulation management
  Overdue loans are loans older than 30 days that have not been returned.
  The reservation queue is first-come, first-served and is processed on return.
"""

DATA_HELP = """
Data management
  Users are exported as CSV without password hashes. Books are exported as JSON.
  Import accepts JSON (a list of records, or an object with users/books lists) or CSV with headers.
  Backups are stored in data/backup; restoring overwrites the current database after confirmation.
  Charts are saved as PNG files in data/charts.
"""

INPUT_FORMAT_HELP = """
Input formats
  Student ID : 1-20 letters or digits, no special characters.
  Password   : cannot be empty (up to 64 characters).
  Name       : 1-20 characters; Chinese characters and English letters.
  Contact    : optional phone number or email address, up to 30 characters.
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Dates      : YYYY-MM-DD, for example 2024-03-15.
  Quantities : non-negative whole numbers.
  Type /cancel at any prompt to abort the current operation.
"""

FUNCTION_HELP = """
Functions
  Login / Register: access your account or create a regular user account.
  Borrow / Return: circulate books; stock and records update automatically.
  Reserve: join the queue for an out-of-stock book.
  Search: find books by one or more criteria.
  Administration: manage users, books, circulation, statistics, data and backups.
"""

SHORTCUT_HELP = """
Shortcut keys
  Numbers select the listed option. Letters in brackets are shortcut keys.
  h  Show help for the current menu.
  0  Go back to the previous menu (or exit from the main menu).
  /cancel  Abort the current input prompt.
"""
