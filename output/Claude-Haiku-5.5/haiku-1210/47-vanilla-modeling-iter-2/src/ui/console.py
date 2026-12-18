"""Console helpers: input, validation loops, menus and table printing."""
import getpass


class ExitRequested(Exception):
    """Raised when the user interrupts input (Ctrl+C / end of input)."""


def read_input(prompt_text=""):
    try:
        return input(prompt_text).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def read_password(prompt_text="Password: "):
    try:
        return getpass.getpass(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitRequested()


def pause():
    read_input("Press Enter to continue...")


def confirm(message):
    return read_input(f"{message} [y/N]: ").lower() in ("y", "yes")


def ask_validated(label, check, optional=False):
    """Prompt until check(value) passes. Optional fields may be left blank (returns '')."""
    while True:
        value = read_input(f"{label}: ")
        if optional and not value:
            return ""
        ok, error = check(value)
        if ok:
            return value
        print(f"  [!] {error}")


def ask_keep(label, current, check):
    """Prompt for a replacement value; blank input keeps the current value (returns None)."""
    shown = "-" if current in (None, "") else current
    while True:
        value = read_input(f"{label} [{shown}]: ")
        if not value:
            return None
        ok, error = check(value)
        if ok:
            return value
        print(f"  [!] {error}")


def choose(title, options):
    """Show a menu and return the selected option key.
    options: list of (key, shortcut, label). Accepts the key number or the shortcut letter."""
    print()
    print("=" * 60)
    print(f" {title}")
    print("=" * 60)
    for key, shortcut, label in options:
        print(f"  [{key}] {label}  (shortcut: {shortcut})")
    while True:
        raw = read_input("Select an option: ").lower()
        if not raw:
            continue
        for key, shortcut, _ in options:
            if raw == key or raw == shortcut.lower():
                return key
        print("  [!] Invalid option. Enter a number or a shortcut key.")


def print_section(title):
    print()
    print(f"--- {title} ---")


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    text_rows = [["" if c is None else str(c) for c in row] for row in rows]
    widths = [len(h) for h in headers]
    for row in text_rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    line = "  " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    print(line)
    print("  " + "-+-".join("-" * w for w in widths))
    for row in text_rows:
        print("  " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
