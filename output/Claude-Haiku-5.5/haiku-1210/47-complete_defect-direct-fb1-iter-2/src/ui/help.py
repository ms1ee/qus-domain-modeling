"""Help information: input formats, function descriptions and shortcut keys."""
from ui.console import pause, print_header, run_menu


def show_input_formats():
    print_header("INPUT FORMAT INSTRUCTIONS")
    print("""  Student ID : 1-20 letters or digits, no spaces or symbols (e.g. 20230001)
  Name       : 1-20 characters, Chinese or English letters, digits, spaces
  Password   : non-empty, up to 64 characters
  Contact    : optional, up to 30 characters (phone number or e-mail)
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended)
  Title      : 1-30 characters; Author: 1-20 characters
  Category   : optional, up to 10 characters; Publisher: optional, up to 30 characters
  Dates      : YYYY-MM-DD (e.g. 2024-03-15)
  Quantities : non-negative whole numbers
  Cancel any prompt by typing /cancel""")
    pause()


def show_function_descriptions():
    print_header("FUNCTION DESCRIPTIONS")
    print("""  Regular users:
    Borrow      - borrow an available book (max 5 books, 30-day loan period)
    Return      - return a borrowed book; the reservation queue is processed automatically
    Reserve     - queue for a book that is currently out of stock
    My records  - view currently borrowed, reserved and past items
    Search      - multi-condition search by title, author, category, publisher, book ID
    Book status - book details, current loans and reservation queue

  Administrators (in addition to the regular user functions):
    User management - list, add, update, delete users and change roles
    Book management - add, update, delete (with confirmation), list and search books
    Circulation     - view active loans (with overdue flags), process returns
    Statistics      - totals, low-stock books (stock < 3), circulation ranking, PNG charts
    Data            - export users (CSV) and books (JSON), import JSON/CSV, backup and restore""")
    pause()


def show_shortcut_keys():
    print_header("SHORTCUT KEYS")
    print("""  Type the option number or its shortcut letter in any menu.
  b  - go back to the previous menu (logs out from the user menu)
  h  - show help information
  x  - exit the system (main menu)
  /cancel - abort the current input prompt
  Enter   - repeat the menu prompt / skip optional fields""")
    pause()


def show_help_menu():
    run_menu(
        "HELP INFORMATION",
        [
            ("f", "Input format instructions", show_input_formats),
            ("d", "Function descriptions", show_function_descriptions),
            ("k", "Shortcut key prompts", show_shortcut_keys),
        ],
        allow_back=True,
        show_help_item=False,
    )
