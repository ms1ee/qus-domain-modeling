"""Help information screens."""
from cli.common import run_menu


def show_input_format_help():
    print("""
INPUT FORMAT RULES
  Student ID : 1-20 characters, letters and digits only, no spaces or symbols.
  Password   : 6-40 characters (stored as an MD5 hash, never in plain text).
  Name       : 1-20 characters, Chinese or English letters, spaces, . ' -
  Contact    : optional, 1-30 characters (phone number or e-mail address).
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Pub. date  : optional, YYYY-MM-DD (e.g. 2020-09-01), must be a real date.
  Stock      : non-negative whole number.
  Type /cancel at any input prompt to abort the current operation.
""")


def show_function_help():
    print("""
FUNCTION DESCRIPTIONS
  Regular users : borrow (max 5 books, max 2 copies of the same title), return,
                  reserve an out-of-stock book (queue number is shown), view own
                  records (borrowed / reservations / history), search and view book status.
  Administrators: user management (list, view, register, edit, delete, change role),
                  book management (add, search, status, edit, delete, list),
                  circulation management (borrow/return/reserve for any student),
                  system statistics (overview, low stock, circulation frequency, PNG charts),
                  data management (export users CSV / books JSON, import JSON or CSV,
                  backup and restore).
  Books with circulation records cannot be deleted.
  Books with fewer than 5 copies appear in the low-stock statistics.
  Operations are written to logs/operation.log; errors go to logs/system.log.
""")


def show_shortcut_help():
    print("""
SHORTCUT KEYS
  Every menu option can be selected by its number or by its shortcut letter.
  h = help        q = quit the program        0 = back to the previous menu
  Main menu:  l login, r register, s search books, b borrow without login,
              i system information, x exit
  User menu:  b borrow, r return, v reserve, m my records, s search,
              d book status, 0 logout
  Admin menu: u users, k books, c circulation, t statistics, d data, p regular functions
""")


def show_default_account_help():
    print("""
DEFAULT ADMINISTRATOR ACCOUNT
  Student ID : admin
  Password   : admin123
  Please change this password (User management > Edit user) after the first login.
""")


def show_help_overview():
    options = [
        ("1", "i", "Input format rules"),
        ("2", "f", "Function descriptions"),
        ("3", "k", "Shortcut keys"),
        ("4", "a", "Default administrator account"),
        ("0", "", "Back"),
    ]
    handlers = {
        "1": show_input_format_help,
        "2": show_function_help,
        "3": show_shortcut_help,
        "4": show_default_account_help,
    }
    run_menu("Help Information", options, handlers)
