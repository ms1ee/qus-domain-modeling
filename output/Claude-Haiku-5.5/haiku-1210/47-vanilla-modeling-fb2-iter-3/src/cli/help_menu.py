"""Help center: input formats, function descriptions and shortcut keys."""
from cli.ui import choose, pause, print_header

INPUT_HELP = """Input format instructions
  Student ID : 1-20 characters, letters and digits only, no special characters.
  Password   : 6-32 characters. Enter it twice when registering.
  Name       : 1-20 characters, Chinese or English letters, spaces, dots, hyphens.
  Contact    : optional phone number or email address, up to 30 characters.
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Title      : 1-30 characters.  Author: 1-20 characters.
  Category   : optional, up to 10 characters.  Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (for example 2024-03-15). Invalid dates are rejected.
  Stock      : non-negative whole number.
  File paths : .json or .csv files for import; any writable path for export.
  Tip        : press Enter on optional prompts to skip them."""

FUNCTION_HELP = """Function descriptions
  Borrow a book  : borrow one copy; limits are 5 books (users) and 10 books (administrators).
  Return a book  : return a borrowed copy; the reservation queue is notified in order.
  Reserve a book : join the queue when no copies are available.
  Search books   : fuzzy title search; exact author, category, book ID and publisher search.
  History        : your current loans, reservations and past records.
  Book status    : stock, borrowers and the reservation queue for one book.
  User management: list, register, view, update, change role or delete accounts.
  Book management: add, update, delete (only without circulation records), search.
  Circulation    : view active and overdue loans; borrow or return on behalf of a user.
  Statistics     : totals, low-stock list, circulation ranking, PNG charts in data/charts.
  Data           : import/export users and books (JSON/CSV), backup and restore database."""

SHORTCUT_HELP = """Shortcut keys
  Each menu item can be chosen by its number or by its shortcut letter.
  0 or b : go back to the previous menu (or log out from the user menu).
  /cancel: type at any text prompt to abandon the current action.
  Enter  : on optional prompts, skip the field; on update prompts, keep the current value.
  Menus  : the letter in brackets next to each item is its shortcut."""

HELP_OPTIONS = [
    ("i", "Input format instructions"),
    ("f", "Function descriptions"),
    ("k", "Shortcut keys"),
]
HELP_TEXTS = [
    ("INPUT FORMAT INSTRUCTIONS", INPUT_HELP),
    ("FUNCTION DESCRIPTIONS", FUNCTION_HELP),
    ("SHORTCUT KEYS", SHORTCUT_HELP),
]


def run_help_menu() -> None:
    while True:
        index = choose("HELP CENTER", HELP_OPTIONS)
        if index is None:
            return
        title, text = HELP_TEXTS[index]
        print_header(title)
        print(text)
        pause()
