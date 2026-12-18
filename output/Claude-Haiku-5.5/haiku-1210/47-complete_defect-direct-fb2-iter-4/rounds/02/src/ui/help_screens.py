"""Help information shown from every menu (press '?' or choose Help)."""

INPUT_FORMAT_HELP = r"""
INPUT FORMAT INSTRUCTIONS
  Student ID : letters and digits only, 1-20 characters, no spaces or symbols.
  Name       : 1-20 characters; Chinese or English letters, digits, spaces, '.' and '-'.
  Password   : cannot be empty, at most 64 characters.
  Contact    : phone number (e.g. +86 13800138000) or e-mail address, up to 30 characters.
  Book ID    : letters, digits and hyphens (ISBN recommended), 1-30 characters.
  Title      : 1-30 characters.
  Author     : 1-20 characters.
  Category   : optional, up to 10 characters (e.g. Literature, Science).
  Publisher  : optional, up to 30 characters.
  Dates      : YYYY-MM-DD (e.g. 2023-09-01), must be a real calendar date.
  Stock      : a non-negative whole number (e.g. 0, 5).
  Text fields do not accept < > { } ; ` or backslash characters.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Main menu
    User login        : sign in as a regular user or an administrator.
    User registration : create a regular user account (student ID, name, password, contact).
    System information: database status, file locations and counts.
  Regular user menu
    Borrow            : borrow an available book (max 5 loans, 30-day loan period).
    Return            : return a book you borrowed; the next reader in the queue is notified.
    Reserve           : join the queue for a book that is out of stock.
    Circulation       : view current loans with due dates, reservations and past records.
    Search            : fuzzy title search; exact author, category, book ID or publisher search.
    Book status       : details and availability of one book.
  Administrator menu
    User management       : list, add, edit, change role, delete users.
    Book management       : add, update, delete, search and list books.
    Circulation management: active loans, overdue loans, reservation queues.
    Statistics            : totals, low-stock books (stock < 3), circulation ranking, PNG charts.
    Data management       : backup, restore, JSON/CSV import and export.
    Regular user functions: the regular user menu.
    View system log       : latest entries of logs/system.log.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS AND NAVIGATION
  Enter the menu number or the letter shown in [brackets] to select an option.
  0       : go back to the previous menu (or exit from the main menu).
  ?       : show this help screen from any menu.
  /cancel : type at any prompt to abort the current operation.
  Ctrl+C or Ctrl+D : exit the program immediately.
  Destructive actions (delete book, delete user, restore) ask for a 'yes' confirmation.
"""

TOPICS = {
    "1": ("Input format instructions", INPUT_FORMAT_HELP),
    "2": ("Function descriptions", FUNCTION_HELP),
    "3": ("Shortcut keys and navigation", SHORTCUT_HELP),
}


def show_help_menu():
    """Display the help topic selection until the user goes back."""
    while True:
        print()
        print("=" * 64)
        print(" HELP")
        print("=" * 64)
        for key, (title, _text) in TOPICS.items():
            print(f"  {key}. {title}")
        print("  0. Back")
        try:
            choice = input("\nSelect a help topic: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if choice in ("0", ""):
            return
        if choice in TOPICS:
            print(TOPICS[choice][1])
            try:
                input("Press Enter to continue...")
            except (EOFError, KeyboardInterrupt):
                print()
                return
        else:
            print("  Invalid option.")
