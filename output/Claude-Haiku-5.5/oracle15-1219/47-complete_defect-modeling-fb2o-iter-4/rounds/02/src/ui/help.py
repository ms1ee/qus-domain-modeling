"""Help information screens."""
from ui.console import Menu


def show_input_help():
    print("""
INPUT FORMAT INSTRUCTIONS
  Student ID : letters and digits only, 1-20 characters, no special characters.
  Name       : 1-20 characters; Chinese or English letters, digits, spaces, . - '
  Password   : required, up to 64 characters. Stored as an MD5 hash only.
               Alphanumeric passwords are recommended.
  Contact    : optional, up to 30 characters (phone number or email).
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN recommended).
  Book title : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.
  Dates      : YYYY-MM-DD (for example 2024-03-15).
  Stock      : non-negative whole number.
  Import     : JSON (a list of records) or CSV (header row). Book keys: BookId, BookName,
               Auth, Category, Publisher, PublishTime, NumStorage. User keys: StudentId,
               Name, Password, tel, IsAdmin.
  Cancel     : type !cancel at any input prompt to abort the current operation.
""")


def show_function_help():
    print("""
FUNCTION DESCRIPTIONS
  Register     : create a regular user account with student ID, name, password, contact.
  Login        : regular users get the user menu; administrators get the admin menu.
  Borrow       : borrow an available book. Limit of 5 active loans; loan period 30 days.
  Return       : return a borrowed book; stock is restored and the record is closed.
  Reserve      : join the queue for a book that is currently unavailable.
  Cancel resv. : leave the reservation queue.
  Search       : fuzzy title search, or exact author/category/book ID/publisher filters.
  Book status  : book details plus who has it on loan and the reservation queue.
  Administrator: user management, book management, circulation management,
                 statistics (low stock < 3 copies, circulation frequency, charts),
                 data export (users CSV, books JSON), import, backup and restore.
  Logs         : key operations are recorded in logs/system.log.
  Charts       : PNG charts are saved in data/charts.
  Backups      : SQLite backups are saved in data/backup (automatic every 24 hours).
  Default admin: ID 'admin', password 'admin123' (created on first run; change it).
""")


def show_shortcut_help():
    print("""
SHORTCUT KEYS
  Enter the option number or the shortcut shown in parentheses (for example 'bo' for borrow).
  0 or b  : go back to the previous menu (or exit from the main menu).
  h       : show help for the current menu.
  q       : quit the system from any menu.
  !cancel : cancel the current input or operation.
""")


def show_help_menu():
    """Display the help menu with three help topics."""
    Menu(
        "HELP INFORMATION",
        [
            ("1", "in", "Input format instructions", show_input_help),
            ("2", "fn", "Function descriptions", show_function_help),
            ("3", "sc", "Shortcut key prompts", show_shortcut_help),
        ],
        help_callback=show_shortcut_help,
        back_label="Back",
    ).run()
