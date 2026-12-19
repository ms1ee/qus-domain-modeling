"""Built-in help information: input formats, function descriptions and shortcut keys."""

INPUT_FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 letters or digits, no spaces or special characters.
  Name       : 1-20 characters; Chinese or English letters, spaces, dots, hyphens.
  Password   : required, up to 64 characters (stored as an MD5 hash).
  Contact    : phone number (digits, +, -, spaces, parentheses) or email address.
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
  Book title : 1-30 characters. Author: 1-20 characters. Category: up to 10.
  Publisher  : up to 30 characters.
  Date       : YYYY-MM-DD (for example 2024-09-01).
  Stock      : non-negative whole number.
  Import file: .json (list of records, or object with a 'books'/'users' list) or .csv with a header row.
               Passwords in user import files are plain text and are hashed on import.
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Main menu        : log in, register a new regular user, view system information.
  Regular user     : borrow (limit 5 books, 30-day loan), return, reserve an out-of-stock
                     book (queue), cancel a reservation, query history / search / book status.
  Administrator    : user management (add, view, edit, role, delete), book management
                     (add, edit, delete, search, import, export), circulation management,
                     system statistics with charts, backup / restore, JSON and CSV data import/export.
  Deletions        : books and users require typing YES to confirm.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS AND NAVIGATION
  Numbers      : type the option number shown in the menu, e.g. 1.
  Letters      : type the shortcut key shown in brackets, e.g. b.
  0 or q       : go back to the previous menu (or exit from the main menu).
  h            : show help information from any menu.
  /back        : cancel the current input prompt and return to the menu.
  Ctrl+C       : interrupt and exit the program safely.
"""

HELP_TOPICS = {
    "1": ("Input format instructions", INPUT_FORMAT_HELP),
    "2": ("Function descriptions", FUNCTION_HELP),
    "3": ("Shortcut keys and navigation", SHORTCUT_HELP),
}


def show_help_menu():
    """Display the help topic menu until the user goes back."""
    while True:
        print("\n" + "=" * 64)
        print(" HELP")
        print("=" * 64)
        for key, (title, _) in HELP_TOPICS.items():
            print(f"  [{key}] {title}")
        print("  [0] Back")
        choice = input("Select a help topic: ").strip().lower()
        if choice in ("0", "q", ""):
            return
        if choice in HELP_TOPICS:
            print(HELP_TOPICS[choice][1])
        else:
            print("[ERROR] Invalid help topic.")
