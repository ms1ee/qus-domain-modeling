"""Help texts for the command-line interface."""

INPUT_FORMAT_HELP = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 4-10 letters or digits (no spaces or symbols), e.g. 2023001
  Name       : 1-20 characters (Chinese or English letters, spaces, . ' -)
  Password   : 6-20 characters, no spaces
  Contact    : phone number (digits, spaces, + - ( )) or email; optional
  Book ID    : 1-30 letters, digits or hyphens (ISBN recommended), unique
  Title      : 1-30 characters;  Author: 1-20;  Category: 1-10;  Publisher: 1-30
  Date       : YYYY-MM-DD (e.g. 2024-03-15), must be a real calendar date
  Stock      : whole number from 0 to 100000
  Any prompt : type /back to cancel the current operation
"""

FUNCTION_HELP = """
FUNCTION DESCRIPTIONS
  Regular users : borrow (max 5 books), return, reserve unavailable books,
                  view records (borrowed / reserved / history), search and
                  check book status, change password.
  Administrators: user management (CRUD, roles), book management (CRUD, search),
                  circulation monitoring (loans, reservations, overdue),
                  statistics and charts (PNG in data/charts), data import/export
                  (users CSV/JSON, books JSON/CSV), backup and restore, plus
                  all regular user functions (borrow limit 10).
  Loan period   : 30 days. Reservations are served first-come, first-served
                  when a copy is returned.
"""

SHORTCUT_HELP = """
SHORTCUT KEYS
  Numbers select the listed option. Letters in brackets are shortcuts.
  h : show help for the current menu      0 : go back / logout / exit
  /back : cancel the current input prompt
  Ctrl+C or end-of-input (Ctrl+D / Ctrl+Z) : leave the program safely
"""

HELP_TOPICS = {
    "general": "Use the number or shortcut letter of an option. Type h for help and 0 to go back.",
    "main": "Register a new account (2) or log in (1). Administrators get the admin menu; "
            "regular users get the user menu.",
    "user": "Borrow (b), return (r), reserve (v), records (m), search (s), status (t), "
            "change password (p). Your borrow limit is 5 books.",
    "admin": "Choose a management area. Logout (0) returns you to the main menu.",
    "user_mgmt": "Add, view, update or delete accounts and change roles. You cannot delete "
                 "or demote your own account while logged in.",
    "book_mgmt": "Add (a), update (u), delete (d), search (s) and status (t) of books. A book ID "
                 "must be unique; deletion requires confirmation.",
    "circulation": "Monitor active loans, the reservation queue and overdue items.",
    "statistics": "View a system summary, low-stock books (stock < 3), circulation frequency, "
                  "or generate PNG charts in data/charts.",
    "data": "Export users (CSV) and books (JSON); import JSON or CSV files; create or restore "
            "database backups stored in data/backup.",
}


def show_help(topic: str = "general") -> None:
    print(HELP_TOPICS.get(topic, HELP_TOPICS["general"]))


def show_input_format_help() -> None:
    print(INPUT_FORMAT_HELP)


def show_function_help() -> None:
    print(FUNCTION_HELP)


def show_shortcut_help() -> None:
    print(SHORTCUT_HELP)
