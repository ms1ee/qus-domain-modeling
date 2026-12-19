"""Help information: input formats, function descriptions and shortcut keys."""
from cli.menu_utils import Menu, MenuItem, pause, print_title

INPUT_FORMATS = """
Student ID : 1-20 letters or digits, no spaces or symbols (e.g. S2024001).
Password   : 6-40 characters. Keep it private; it is stored as an MD5 hash.
Name       : 1-20 characters; letters, digits, spaces, dots, hyphens, apostrophes.
Contact    : phone number or e-mail address, up to 30 characters (optional).
Book ID    : 1-30 letters, digits or hyphens (ISBN recommended). Must be unique.
Title      : 1-30 characters. Author: 1-20. Category: 1-10. Publisher: 1-30.
Date       : YYYY-MM-DD, must be a real calendar date (e.g. 2023-09-01).
Quantity   : a non-negative whole number.
"""

FUNCTIONS = """
Main menu     : log in, register a new regular user, view system information.
Regular user  : borrow (max 5 books, 2 copies of one title), return, reserve out-of-stock
                books (queue), cancel reservations, view history, search, book status.
Administrator : user management (CRUD, roles), book management (CRUD, search, status),
                circulation (on behalf of students, overdue list), statistics and charts,
                JSON/CSV import and export, backup and restore.
"""

SHORTCUTS = """
Enter the option number or its letter shortcut (case-insensitive).
'?' lists the shortcut keys of the current menu.
'!' cancels the current input prompt.
Option '0' or the 'q' / 'b' shortcut returns to the previous menu.
Critical actions (deleting books or users) ask for confirmation (y/N).
"""


class HelpMenu:
    def __init__(self):
        self.menu = Menu("HELP INFORMATION", [
            MenuItem("1", "i", "Input format instructions", self.show_formats),
            MenuItem("2", "f", "Function descriptions", self.show_functions),
            MenuItem("3", "k", "Shortcut key prompts", self.show_shortcuts),
            MenuItem("0", "b", "Back to main menu", None, back=True),
        ])

    def run(self):
        self.menu.run()

    def show_formats(self):
        print_title("INPUT FORMAT INSTRUCTIONS")
        print(INPUT_FORMATS)
        pause()

    def show_functions(self):
        print_title("FUNCTION DESCRIPTIONS")
        print(FUNCTIONS)
        pause()

    def show_shortcuts(self):
        print_title("SHORTCUT KEYS")
        print(SHORTCUTS)
        pause()
