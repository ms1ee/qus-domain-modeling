"""Help information: input formats, function descriptions and shortcut keys."""

from cli.console import pause, print_banner
from cli.menu import Menu, MenuItem

INPUT_FORMAT_HELP = """\
Student ID : 4-20 letters or digits, no special characters.
Password   : 6-20 characters, no spaces.
Name       : 1-20 characters; Chinese or English letters, spaces, dots, hyphens.
Contact    : optional phone number (e.g. +8613800000000) or email address.
Book ID    : 1-30 letters, digits or hyphens (ISBN recommended). Must be unique.
Title      : 1-30 characters. Author: 1-20 characters.
Category   : optional, up to 10 characters. Publisher: optional, up to 30 characters.
Date       : YYYY-MM-DD (e.g. 2024-02-29). Must be a real calendar date.
Stock      : a non-negative whole number.

Type 'cancel' at any prompt to abort the current operation.
Characters such as < > ; " \\ | { } [ ] $ % = * are not accepted in text fields."""

FUNCTION_HELP = """\
Main menu
  Login            - sign in as a regular user or an administrator.
  Registration     - create a regular user account.
  System info      - database status and system counts.

Regular user
  Borrow           - borrow an available book (limit 5 books at a time, 30-day loan period).
  Return           - return a borrowed book; stock is restored automatically.
  Reserve          - join the queue for a book with no free copies.
  Query            - view your circulation record, search books, view book status.

Administrator (in addition to all regular user functions)
  User management  - list, view, update, change permissions, delete users.
  Book management  - add, update, delete (with confirmation), search and list books.
  Circulation      - borrow, return, reserve or review records for any student; overdue loans.
  Statistics       - totals, low-stock books (< 3 copies), circulation ranking, PNG charts.
  Data             - export users (CSV) and books (JSON), import JSON/CSV, backup and restore.

Loans are limited to 5 books for regular users and 10 for administrators."""

SHORTCUT_HELP = """\
Every menu option has a number and a shortcut letter/word:
  Number or shortcut both select an option (for example '1' or 'b' for Borrow).
  0 or 'back'  - return to the previous menu (Logout in the user menu).
  h, help, ?   - show help information from any menu.
  cancel       - abort the current input prompt.
  Ctrl+C       - exit the program safely at any time.

Confirmation prompts accept 'y' or 'yes'; anything else cancels the action."""


def _show(title, text):
    def action():
        print_banner(title)
        print(text)
        pause()

    return action


def show_help_menu():
    """Open the help menu."""
    menu = Menu(
        "Help Information",
        [
            MenuItem("1", "i", "Input format instructions", _show("Input Format", INPUT_FORMAT_HELP)),
            MenuItem("2", "f", "Function descriptions", _show("Function Descriptions", FUNCTION_HELP)),
            MenuItem("3", "s", "Shortcut key prompts", _show("Shortcut Keys", SHORTCUT_HELP)),
        ],
        back_label="Return",
    )
    menu.run()
