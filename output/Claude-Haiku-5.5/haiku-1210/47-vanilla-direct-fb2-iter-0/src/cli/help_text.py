"""Help texts for the command-line interface."""
from cli.console import print_info, print_title

INPUT_FORMATS = """
  Student ID : 1-20 letters or digits, no spaces or special characters (e.g. 20230001)
  Password   : 6-32 characters; stored only as an MD5 hash
  Name       : 1-20 characters; Chinese characters, English letters, spaces, '.', ''' and '-'
  Contact    : optional, 1-30 characters (phone number or e-mail address)
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended, must be unique)
  Title      : 1-30 characters          Author : 1-20 characters
  Category   : optional, 1-10 characters
  Publisher  : optional, 1-30 characters
  Dates      : YYYY-MM-DD, e.g. 2024-03-15 (the date must exist)
  Stock      : a non-negative whole number, e.g. 5
  Files      : .json or .csv paths, e.g. data/export/books.json
"""

FUNCTIONS = """
  Regular users : borrow (max 5 books), return, reserve a book that is out of stock,
                  cancel a reservation, search books, view personal history, view book status.
  Administrators: user management (list, view, add, update, change permission, delete),
                  book management (add, update, delete, search, list, status),
                  circulation management (active loans, overdue loans, reservation queues),
                  system statistics (summary, low stock < 3 copies, circulation ranking, PNG charts),
                  data management (export users CSV, export books JSON, import JSON/CSV,
                  backup, restore, view system log).
  Loan rules    : 30-day loan period; a book cannot be borrowed twice by the same user;
                  borrowing is blocked when the book is out of stock.
"""

SHORTCUTS = """
  Numbers       : type the option number shown in the menu (e.g. 1)
  Letters       : type the shortcut key shown in [brackets] (e.g. b for borrow)
  0 or q        : go back to the previous menu (or exit from the main menu)
  ?             : show context help for the current menu
  /cancel       : cancel the current input prompt and return to the menu
  Ctrl+C        : interrupt and exit the program safely
"""

CONTEXT = {
    "main": "Log in with your student ID, register a new account, view system information, or exit.",
    "user": "Borrow/return/reserve books. Use the Query menu to search books and view your records.",
    "query": "Search books by title (fuzzy), author, category, book ID or publisher; view history and status.",
    "admin": "Choose a management area. Regular user functions are available through option 6.",
    "book": "Add, update, delete, search and inspect books. Books with circulation records cannot be deleted.",
    "circulation": "Monitor active loans, overdue books and reservation queues.",
    "statistics": "View system totals, low-stock books, circulation ranking and generate PNG charts (data/charts).",
    "data": "Export or import users and books, back up or restore the database, and view the system log.",
    "general": "Use numbers or shortcut keys to choose options. Type 0 or q to go back.",
}


def show_input_formats():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print_info(INPUT_FORMATS)


def show_function_help():
    print_title("FUNCTION DESCRIPTIONS")
    print_info(FUNCTIONS)


def show_shortcut_help():
    print_title("SHORTCUT KEYS AND NAVIGATION")
    print_info(SHORTCUTS)


def show_context_help(topic):
    print_title("CONTEXT HELP")
    print_info("  " + CONTEXT.get(topic, CONTEXT["general"]))
    print_info("  Type ? in any menu for context help, /cancel to abort a prompt.")
