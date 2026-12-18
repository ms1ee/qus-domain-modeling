"""Help screens: input formats, function descriptions and shortcut keys."""
from cli.console import MenuItem, print_title, run_menu


def show_input_help():
    print_title("Input format instructions")
    print("""
  Student ID : 4-20 letters or digits, no spaces or symbols (e.g. 2021001)
  Name       : 1-20 characters; English or Chinese letters, digits, spaces, . ' -
  Password   : 6-20 characters, no spaces; stored only as an MD5 hash
  Contact    : optional; phone number (digits, + - spaces parentheses) or email
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended)
  Title      : 1-30 characters        Author : 1-20 characters
  Category   : optional, up to 10 characters
  Publisher  : optional, up to 30 characters
  Pub. date  : optional; YYYY-MM-DD (e.g. 2020-09-01); must be a real date
  Stock      : non-negative whole number (total copies)
  Import     : .json (list of records, or {"users": [...]} / {"books": [...]})
               or .csv with a header row; field names are matched loosely
  Cancel     : type /cancel at any prompt to abandon the current operation
""")


def show_function_help():
    print_title("Function descriptions")
    print("""
  Regular users
    Borrow        Borrow a book if you are verified, it is in stock, not already
                  on loan to you, and you are below your loan limit (5 books).
    Return        Return a book you have on loan; stock and records are updated.
    Reserve       Join the queue for an out-of-stock book (queue number shown).
    Cancel        Cancel one of your reservations.
    Search        Fuzzy title search, exact author/category/publisher/ID search.
    Records       Your books on loan (with due dates), reservations and history.
    Book status   Details, current loans and reservation queue for one book.

  Administrators (in addition to the user functions above)
    User mgmt     List, view, register, update, change role, delete users.
    Book mgmt     Add, update, delete (confirmation required), search, list books.
    Circulation   All active loans, overdue loans and reservation queues.
    Statistics    Totals, low-stock books (< 3 copies), circulation frequency and
                  PNG charts saved to data/charts.
    Data export   Users to CSV (no passwords), books to JSON, in data/export.
    Data import   Users and books from JSON or CSV files.
    Backup        Create a backup, list backups, restore from a backup
                  (stored in data/backup; a periodic backup runs every 24 hours).

  Loan period is 30 days. Logs are written to logs/system.log.
""")


def show_shortcut_help():
    print_title("Shortcut keys")
    print("""
  Every menu:  type the number OR the shortcut letter shown in brackets
               0 or q  go back (or log out / exit at the top level)
               ?       open the help screen
               /cancel abort the current form at any prompt

  Main menu:   l login   r register   s system info   h help
  User menu:   o borrow  r return  v reserve  c cancel reservation
               s search  m my records  k book status
  Admin menu:  u users  g books  c circulation  t statistics  x export
               i import  p backup  y regular user functions
""")


def help_menu():
    run_menu(
        "Help",
        [
            MenuItem("1", "Input format instructions", show_input_help),
            MenuItem("2", "Function descriptions", show_function_help),
            MenuItem("3", "Shortcut keys", show_shortcut_help),
        ],
        back_label="Back",
    )
