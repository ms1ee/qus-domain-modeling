"""Help information: input formats, function descriptions and shortcut keys."""

INPUT_FORMATS = """
INPUT FORMAT INSTRUCTIONS
  Student ID : 1-20 characters, letters and digits only (no spaces or symbols).
  Name       : 1-20 characters; Chinese characters, letters, digits, spaces, '.', '-'.
  Password   : 6-32 characters, no whitespace.
  Contact    : optional; phone number (e.g. +86 13800138000) or e-mail address.
  Book ID    : 1-30 characters; letters, digits and hyphens (ISBN recommended).
  Book title : 1-30 characters.   Author: 1-20 characters.
  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.
  Pub. date  : optional, YYYY-MM-DD (must be a real calendar date).
  Stock      : whole number, 0 or more.
  Yes/No     : y or n.
"""

FUNCTIONS = """
FUNCTION DESCRIPTIONS
  Regular users : borrow (max 5 books), return, reserve (queue for out-of-stock books),
                  cancel reservation, search books, book status, borrowing history.
  Administrators: user management (create/view/update/delete, roles), book management
                  (add/update/delete with confirmation, search, list, import/export),
                  circulation management (active loans, reservation queues),
                  system statistics and charts, data import/export (JSON/CSV),
                  backup and recovery, system logs.
  Administrators may also use every regular-user function (max 10 books on loan).
  Books with circulation records cannot be deleted. Loans are due after 30 days.
"""

SHORTCUTS = """
SHORTCUT KEYS
  b   : go back to the previous menu (cancels the current input)
  h   : show this help at any prompt (or '?')
  0   : same as back / exit in the current menu
  Menus accept the option number or its listed shortcut (e.g. 'br' = borrow).
  Critical actions (deleting books or users, restoring backups) need 'yes' to confirm.
"""

SECTIONS = {
    "1": ("Input format instructions", INPUT_FORMATS),
    "2": ("Function descriptions", FUNCTIONS),
    "3": ("Shortcut keys", SHORTCUTS),
}


def show_help(section=None):
    """Print one help section, or all sections when section is None."""
    if section in SECTIONS:
        print(SECTIONS[section][1])
        return
    for _key, (_title, text) in SECTIONS.items():
        print(text)


def run_help_menu():
    from ui.console import run_menu

    items = [
        ("1", "in", "Input format instructions", lambda: show_help("1")),
        ("2", "fn", "Function descriptions", lambda: show_help("2")),
        ("3", "sc", "Shortcut keys", lambda: show_help("3")),
    ]
    run_menu("Help", items)
