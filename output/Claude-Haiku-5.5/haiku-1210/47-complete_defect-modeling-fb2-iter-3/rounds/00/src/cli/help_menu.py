"""Help information: input formats, function descriptions and shortcut keys."""
from cli.console import print_header, read_line


def show_input_formats() -> None:
    print_header("Help - Input Formats")
    print("  Student ID : letters and digits only, 1-20 characters (no spaces or symbols).")
    print("  Name       : 1-20 characters, Chinese or English letters, spaces, '.', ''' or '-'.")
    print("  Password   : cannot be empty, up to 64 characters. Stored as an MD5 hash.")
    print("  Contact    : optional, up to 30 characters (phone digits or an e-mail address).")
    print("  Book ID    : 1-30 characters, letters/digits/hyphens (ISBN recommended).")
    print("  Title      : 1-30 characters.   Author: 1-20 characters.")
    print("  Category   : optional, up to 10 characters.   Publisher: optional, up to 30 characters.")
    print("  Date       : YYYY-MM-DD (for example 2024-05-31).")
    print("  Stock      : non-negative whole number.")
    print("  Import file: .json (a list of records) or .csv (with a header row).")


def show_function_descriptions() -> None:
    print_header("Help - Function Descriptions")
    print("  Main menu     : login, register, system information, help, exit.")
    print("  User menu     : borrow (max 5 books, 30-day loan), return, reserve an out-of-stock book,")
    print("                  cancel a reservation, view your records, search books, book status,")
    print("                  change your password.")
    print("  Admin menu    : user management, book management, circulation management,")
    print("                  statistics and charts, data import/export, backup/recovery, logs,")
    print("                  and all regular user functions.")
    print("  User mgmt     : list/view/add/update/delete users and change permission levels.")
    print("  Book mgmt     : list/search/add/update/delete books, status, batch import/export.")
    print("  Deletions and other critical actions ask for confirmation.")


def show_shortcuts() -> None:
    print_header("Help - Shortcut Keys")
    print("  Numbers select menu items; letters shown as 'shortcut' select the same item.")
    print("  h : show help          0 or b : go back (sub-menus)")
    print("  Main menu: l login, r register, i system info, ? help, q exit")
    print("  User menu: l borrow, r return, v reserve, c cancel reservation, m my records,")
    print("             s search books, i book status, p change password")
    print("  Admin menu: u users, k books, c circulation, s statistics, d data, t backup,")
    print("             g logs, r regular user functions")
    print("  Press Ctrl+C at any time to exit safely.")


def show_help_overview() -> None:
    topics = {"1": show_input_formats, "2": show_function_descriptions, "3": show_shortcuts}
    while True:
        print_header("Help Center")
        print("  [1] Input format instructions")
        print("  [2] Function descriptions")
        print("  [3] Shortcut keys")
        print("  [0] Back")
        choice = read_line("Select a help topic: ").lower()
        if choice in ("0", "b"):
            return
        if choice in topics:
            topics[choice]()
        else:
            print("  [!] Invalid option.")
