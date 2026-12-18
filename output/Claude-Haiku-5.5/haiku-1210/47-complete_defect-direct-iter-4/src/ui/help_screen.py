"""Help information: input formats, function descriptions and shortcut keys."""
from ui.console import Menu, MenuItem, print_banner, wait_for_enter

INPUT_FORMAT_HELP = """\
Student ID : 1-20 letters or digits only (no spaces or symbols).
Name       : 1-20 characters; Chinese or English letters, spaces, '.', ''' or '-'.
Password   : cannot be empty; up to 64 characters.
Contact    : optional; phone number (e.g. +86 13800000000) or email (e.g. a@b.com).
Book ID    : 1-30 letters, digits or hyphens (ISBN recommended).
Book title : 1-30 characters. Author: 1-20 characters. Category: 1-10 characters.
Publisher  : 1-30 characters.
Date       : YYYY-MM-DD (e.g. 2024-05-31).
Stock      : whole number, 0 or greater.
File import: JSON (list of records) or CSV with a header row.
Type !cancel at any prompt to abort the current action.
"""

FUNCTION_HELP = """\
Main menu      : Login, register, system information, help, exit.
Regular users  : Borrow (max 5 books, 30-day loan), return, reserve a book that is
                 out of stock (queue number is assigned), view personal records,
                 search books (title/author/category/book ID/publisher), book details.
Administrators : User management (list, view, add, update, delete, change role),
                 book management (add, update, delete with confirmation, search,
                 details), circulation management (loans, reservation queue, act for
                 a student), system statistics (overview, low stock below 3 copies,
                 circulation frequency, PNG charts in data/charts), data management
                 (export users CSV, export books JSON, import JSON/CSV, backup,
                 restore, view logs).
Logs are written to logs/system.log. Backups go to data/backup.
Administrators can grant or revoke admin rights; regular accounts created by
import are always regular users.
"""

SHORTCUT_HELP = """\
Numbers select menu items (e.g. 1, 2, 3).
Letters in parentheses are shortcut keys (e.g. 'b' = Borrow in the user menu).
0          : go back to the previous menu (or log out from the administrator menu).
?  / help  : show this help center from any menu.
!cancel    : cancel the current input prompt.
Enter      : continue after a message, or skip an optional field.
"""


def _show_topic(text, title):
    print_banner(title)
    print(text)
    wait_for_enter()


def show_help():
    """Display the help center menu."""
    menu = Menu(
        "HELP CENTER",
        [
            MenuItem("Input format instructions",
                     lambda: _show_topic(INPUT_FORMAT_HELP, "INPUT FORMAT INSTRUCTIONS"), "i"),
            MenuItem("Function descriptions",
                     lambda: _show_topic(FUNCTION_HELP, "FUNCTION DESCRIPTIONS"), "f"),
            MenuItem("Shortcut key prompts",
                     lambda: _show_topic(SHORTCUT_HELP, "SHORTCUT KEYS"), "s"),
        ],
        back_label="Back to previous menu",
    )
    menu.run()
