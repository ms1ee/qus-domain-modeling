"""Help information screens: input formats, function descriptions and shortcut keys."""

from ui.console import Menu, MenuItem, pause, print_title


def _input_formats():
    print_title("INPUT FORMAT INSTRUCTIONS")
    print("""
  Student ID   : 1-20 characters, letters and digits only (no special characters).
  Password     : 6-32 characters. Stored as an MD5 hash, never in plain text.
  Name         : 1-20 characters, Chinese characters or English letters.
  Contact      : optional, phone number (e.g. 13800138000) or email, up to 30 characters.
  Book ID      : 1-30 characters, letters, digits and hyphens (ISBN recommended). Must be unique.
  Book title   : 1-30 characters.
  Author       : 1-20 characters.
  Category     : optional, 1-10 characters (e.g. Literature, Science).
  Publisher    : optional, up to 30 characters.
  Publish date : optional, YYYY-MM-DD (must be a real calendar date).
  Stock        : whole number, 0 or greater.
  Import files : .json (a list of records or an object containing a list) or .csv with a header row.
                 Users need StudentId, Name, Password (optional tel, IsAdmin).
                 Books need BookId, BookName, Auth (optional Category, Publisher, PublishTime, NumStorage).
  Cancel       : type ! at any prompt to cancel the current action.
""")
    pause()


def _function_descriptions():
    print_title("FUNCTION DESCRIPTIONS")
    print("""
  Regular user functions
    Borrow       : borrow one copy (max 2 copies of the same book, 5 books in total).
    Return       : return a borrowed copy; the reservation queue is reported if someone waits.
    Reserve      : join the queue for a book with no available copies.
    Cancel       : cancel your own reservation.
    Search       : fuzzy title search and exact author, category, book ID or publisher search.
    Book status  : details, copies on loan and reservation queue for one book.
    History      : your current loans, reservations and past returns.

  Administrator functions (in addition to the above)
    User management        : list, view, add, update, delete users and change privilege levels.
    Book management        : add, update and delete books (deletion only without circulation records).
    Circulation management : active loans, overdue loans, reservation queue, return on behalf of users.
    System statistics      : totals, low-stock books (fewer than 5 copies), circulation frequency, charts.
    Data management        : export users (CSV/JSON) and books (JSON/CSV), import, backup and restore.
""")
    pause()


def _shortcut_keys():
    print_title("SHORTCUT KEYS")
    print("""
  Number keys      : select the option shown in brackets, e.g. 1 for the first option.
  Shortcut letters : each option has a letter, e.g. b = borrow, t = return (shown in each menu).
  0                : go back to the previous menu (or log out from a user menu).
  ?                : show help for the current menu.
  !                : cancel the current input or action at any prompt.
  Ctrl+C           : stop the program immediately (data already saved is kept).
""")
    pause()


def show_help_menu():
    menu = Menu(
        "HELP INFORMATION",
        [
            MenuItem("1", "i", "Input format instructions", _input_formats),
            MenuItem("2", "f", "Function descriptions", _function_descriptions),
            MenuItem("3", "k", "Shortcut key prompts", _shortcut_keys),
        ],
        footer_label="Back",
    )
    menu.show()
