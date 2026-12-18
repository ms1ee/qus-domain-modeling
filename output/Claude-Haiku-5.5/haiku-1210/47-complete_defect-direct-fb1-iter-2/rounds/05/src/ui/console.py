"""Console helpers: prompts, validated input, confirmations, tables and menus."""
from utils.logger import log_error

CANCEL_TOKEN = "/cancel"
MENU_WIDTH = 64


class MenuExit(Exception):
    """Raised to leave the whole application."""


def ask(prompt):
    """Read a stripped line of input. End-of-input or Ctrl+C leaves the application."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise MenuExit()


def ask_valid(prompt, checker, allow_empty=False):
    """Prompt until the checker accepts the input.

    Returns the input string, "" for an accepted empty value, or None when cancelled.
    """
    while True:
        raw = ask(prompt)
        if raw == CANCEL_TOKEN:
            return None
        if raw == "" and allow_empty:
            return ""
        ok, error = checker(raw)
        if ok:
            return raw
        print(f"  [INVALID] {error} (type {CANCEL_TOKEN} to cancel)")


def confirm(message):
    """Ask a yes/no question. Only 'y' or 'yes' confirm."""
    return ask(f"{message} [y/N]: ").lower() in ("y", "yes")


def pause():
    ask("Press Enter to continue...")


def print_header(title):
    print("=" * MENU_WIDTH)
    print(f" {title}")
    print("=" * MENU_WIDTH)


def print_result(result):
    ok, message = result
    print(("  [OK] " if ok else "  [FAILED] ") + str(message))


def _cell(value):
    return "-" if value is None else str(value)


def print_rows(rows, columns):
    """Print dict rows as a table. columns is a list of (key, title) pairs."""
    if not rows:
        print("  (no records)")
        return
    texts = [[_cell(row.get(key))[:40] for key, _ in columns] for row in rows]
    widths = []
    for index, (_, title) in enumerate(columns):
        widths.append(max([len(title)] + [len(line[index]) for line in texts]))
    header = "  " + " | ".join(title.ljust(width) for (_, title), width in zip(columns, widths))
    print(header)
    print("  " + "-" * (len(header) - 2))
    for line in texts:
        print("  " + " | ".join(text.ljust(width) for text, width in zip(line, widths)))


def run_menu(title, items, allow_back=True, show_help_item=True):
    """Display a menu and dispatch selections.

    items: list of (shortcut, label, handler). Users may type the number or the shortcut.
    'b' returns to the previous menu; 'h' opens the help menu.
    """
    entries = list(items)
    shortcuts = {entry[0] for entry in entries}
    if show_help_item and "h" not in shortcuts:
        from ui.help import show_help_menu
        entries.append(("h", "Help information", show_help_menu))

    while True:
        print()
        print_header(title)
        for number, (shortcut, label, _) in enumerate(entries, start=1):
            print(f"  {number:>2}. {label:<38} [{shortcut}]")
        if allow_back:
            print(f"   b. {'Back to previous menu':<38} [b]")
        raw = ask("Select an option (number or shortcut): ").lower()
        if raw == "":
            continue
        if allow_back and raw in ("b", "back"):
            return
        chosen = None
        if raw.isdigit():
            index = int(raw)
            if 1 <= index <= len(entries):
                chosen = entries[index - 1]
        else:
            for entry in entries:
                if entry[0] == raw:
                    chosen = entry
                    break
        if chosen is None:
            print("  [INVALID] Unknown option. Type h for help.")
            continue
        try:
            chosen[2]()
        except MenuExit:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(title, repr(exc))
            print("  [ERROR] An unexpected error occurred. The operation was not completed.")
