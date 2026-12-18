"""Help screens: overview, input formats, function descriptions and shortcut keys."""

from cli import console


def show_help_overview():
    console.print_title("Help - Overview")
    print("  The Library Management System has two roles:")
    print("    * Regular users: borrow, return, reserve and query books.")
    print("    * Administrators: all regular functions plus user management,")
    print("      book management, circulation management, statistics and data tools.")
    print("  Pick a menu item by typing its number, then press Enter.")


def show_input_format_help():
    console.print_title("Help - Input Formats")
    print("  Student ID : 1-20 characters, letters and digits only.")
    print("  Name       : 1-20 characters, Chinese or English letters, spaces, . ' -")
    print("  Password   : 6-40 characters (typed input is hidden).")
    print("  Contact    : optional, 1-30 characters, phone number or email address.")
    print("  Book ID    : 1-30 characters, letters, digits, - _ . (ISBN recommended).")
    print("  Book title : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, 1-10 characters.   Publisher: optional, 1-30 characters.")
    print("  Date       : YYYY-MM-DD, must be a real calendar date (e.g. 2024-02-29).")
    print("  Stock      : whole number, 0 or greater.")
    print("  Admin flag : 1 = administrator, 0 = regular user.")
    print("  Enter !cancel at any prompt to abort the current action.")


def show_function_help():
    console.print_title("Help - Functions")
    print("  Borrow     : borrow a book (stock must be available; max 2 copies of one title;")
    print("               regular users may hold 5 books, administrators 10).")
    print("  Return     : return a borrowed book; stock is restored automatically.")
    print("  Reserve    : join the queue for a book with no copies available.")
    print("  History    : view current loans, past loans and reservations.")
    print("  Search     : search by title (partial), author, category, book ID or publisher.")
    print("  Book status: view a book's details and who has it borrowed or reserved.")
    print("  Users      : list, view, add, update, delete users and change roles.")
    print("  Books      : add, update (stock changes keep loan counts), delete (no circulation")
    print("               records allowed) and search books.")
    print("  Circulation: active loans, overdue loans, reservation queue, returns, cancellations.")
    print("  Statistics : totals, low-stock books (< 5 copies), circulation ranking, PNG charts.")
    print("  Data       : backup/restore, automatic backups, JSON/CSV import and export.")


def show_shortcut_help():
    console.print_title("Help - Shortcut Keys")
    print("  h : show help          b : go back to the previous menu")
    print("  q : quit the program   !cancel : abort the current form")
    print("  Numbers select menu items. Confirmation prompts require typing 'yes'.")


def run_help_menu():
    console.run_menu(
        "Help",
        [("1", "Overview"), ("2", "Input format instructions"),
         ("3", "Function descriptions"), ("4", "Shortcut keys")],
        {
            "1": show_help_overview,
            "2": show_input_format_help,
            "3": show_function_help,
            "4": show_shortcut_help,
        },
    )
