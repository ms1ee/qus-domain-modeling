"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import MainMenuRequested, pause, print_header, read_choice

INPUT_HELP = """
Input format instructions
  Student ID : 1-20 characters, letters and digits only, cannot be empty.
  Password   : 6-40 characters, cannot be empty. Stored as an MD5 hash.
  Name       : 1-20 characters, Chinese or English letters, spaces allowed.
  Contact    : optional, up to 30 characters (phone number or e-mail).
  Book ID    : 1-30 characters, letters, digits and hyphens (ISBN style).
  Title      : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, up to 10 characters.   Publisher: optional, up to 30.
  Dates      : YYYY-MM-DD (e.g. 2024-05-31). Impossible dates are rejected.
  Stock      : non-negative whole number.
  Optional fields can be skipped by pressing Enter.
  Type 'b' at any prompt to cancel the current operation.
"""

FUNCTION_HELP = """
Function descriptions
  Login / Register   : create an account or sign in. Admin accounts see the administrator menu.
  Borrow             : borrow a book (max 2 copies of one title; 5 books for users, 10 for admins).
  Return             : return a borrowed book; the first reservation in the queue is notified.
  Reserve            : join the queue for a book that is currently out of stock.
  History            : view current loans (with due dates), reservations and past returns.
  Search / Status    : search by title, author, category, book ID or publisher; view circulation details.
  User management    : (admin) list, register, view, update, change roles, delete users.
  Book management    : (admin) add, update, delete (confirmation required) and search books.
  Statistics         : (admin) totals, low-stock list, circulation ranking and PNG charts in data/charts.
  Data / Backup      : (admin) import/export users (CSV) and books (JSON), backups in data/backup.
  Logs               : logs/operation.log (user actions) and logs/system.log (errors and events).

Default administrator account: ID 'admin', password 'admin123' (change it after first login).
"""

SHORTCUT_HELP = """
Shortcut keys
  Number keys : choose a menu option.
  b           : go back to the previous menu (or cancel a prompt).
  h           : show help from any menu.
  q           : return directly to the main menu.
  0           : back (in sub-menus) or exit (in the main menu).
"""


def show_help_menu():
    """Display the help topics menu."""
    topics = {"1": INPUT_HELP, "2": FUNCTION_HELP, "3": SHORTCUT_HELP}
    while True:
        print_header("HELP")
        print("  [1] Input format instructions")
        print("  [2] Function descriptions")
        print("  [3] Shortcut keys")
        print("  [b] Back")
        choice = read_choice()
        if choice in ("b", "0"):
            return
        if choice == "q":
            raise MainMenuRequested()
        if choice in topics:
            print(topics[choice])
            pause()
        else:
            print("  ! Invalid option.")
