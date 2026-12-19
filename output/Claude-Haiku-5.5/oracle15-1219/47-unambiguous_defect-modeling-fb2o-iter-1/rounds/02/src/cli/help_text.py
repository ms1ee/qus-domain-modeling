"""Static help content and the help display helper."""

HELP_TOPICS = {
    "general": """
GENERAL GUIDE
  - Menus are numbered. Type the number or the shortcut letter shown in brackets.
  - Type '?' at any menu to see help for that menu.
  - Type 'b' to go back to the previous menu.
  - Type /cancel at any input prompt to abort the current operation.
  - Critical actions (such as deleting books or users) ask for confirmation.
""",
    "input": """
INPUT FORMAT INSTRUCTIONS
  Student ID : 4-10 letters or digits (e.g. 2024001). No spaces or symbols.
  Password   : 6-32 characters, no spaces.
  Name       : 1-20 characters (Chinese or English).
  Contact    : optional; phone number (e.g. +86 13800000000) or email address.
  Book ID    : 1-30 letters, digits or hyphens; ISBN recommended.
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Date       : YYYY-MM-DD, must be a real calendar date (e.g. 2023-09-01).
  Stock      : a non-negative whole number.
  Import     : .json (a list of records, or an object with a "books"/"users" list)
               or .csv with a header row. Book columns: BookName, BookId, Auth,
               Category, Publisher, PublishTime, NumStorage.
               User columns: StudentId, Name, Password, Tel, IsAdmin.
""",
    "functions": """
FUNCTION DESCRIPTIONS
  Regular users : borrow a book (max 5 at once), return a book, reserve a book
                  when it is out of stock (queue), and query records / book status.
  Administrators: user management, book management (add/modify/delete/search),
                  circulation management (active loans, reservations, overdue),
                  system statistics with charts (PNG in data/charts),
                  data import/export (JSON and CSV), backup and recovery.
  Loan period   : 30 days. Administrators may borrow up to 10 books.
""",
    "shortcuts": """
SHORTCUT KEYS
  Numbers or letters shown in [brackets] select a menu item.
  ?  - help for the current menu
  b  - back to the previous menu (logs out from the user menu)
  /cancel - abort the current prompt
  Ctrl+C  - interrupt and exit the program safely
""",
    "user": """
REGULAR USER MENU
  Borrow   : enter the Book ID of a book in stock; the due date is shown.
  Return   : your current loans are listed; enter the Book ID to return.
  Reserve  : available when a book is out of stock; you get a queue number.
  Query    : your borrowing history, book search and book status.
""",
    "admin": """
ADMINISTRATOR MENU
  User management  : list, register, update, change role, delete users.
  Book management  : add, modify, delete, search and inspect books.
  Circulation      : active loans, reservation queues, overdue items, return on behalf.
  Statistics       : summary, low-stock list (stock < 3), circulation ranking, charts.
  Data             : export users (CSV) and books (JSON); import users/books.
  Backup           : backup now, list and restore backups.
""",
}


def show_help(topic="general"):
    print(HELP_TOPICS.get(topic, HELP_TOPICS["general"]))
    input("Press Enter to continue...")
