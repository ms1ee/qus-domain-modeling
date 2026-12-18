"""Console helpers: validated prompts, tables, confirmations and menu navigation."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "!cancel"


class CancelOperation(Exception):
    """Raised when the user types !cancel at a prompt."""


class GoToMain(Exception):
    """Raised when the user presses 'm' to jump back to the main menu."""


def print_title(title):
    print()
    print("=" * 64)
    print(f" {title}")
    print("=" * 64)


def _cell(value):
    return "" if value is None else str(value)


def _fit(text, width):
    return text if len(text) <= width else text[:max(width - 2, 1)] + ".."


def print_dict_table(headers, keys, rows):
    data = [[_cell(row.get(key)) for key in keys] for row in rows]
    if not data:
        print("  (no records)")
        return
    widths = [len(h) for h in headers]
    for line in data:
        for i, cell in enumerate(line):
            widths[i] = min(max(widths[i], len(cell)), 40)
    print("  " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  " + "-+-".join("-" * w for w in widths))
    for line in data:
        print("  " + " | ".join(_fit(cell, widths[i]).ljust(widths[i]) for i, cell in enumerate(line)))


def print_kv(label, value):
    print(f"  {label:<22}: {_cell(value) or '-'}")


def ask(label, validator=None, optional=False):
    """Prompt for text until it passes validation. Returns the stripped text."""
    while True:
        raw = input(f"{label}: ").strip()
        if raw.lower() == CANCEL_TOKEN:
            raise CancelOperation()
        if raw == "" and optional:
            return ""
        if validator is None:
            if raw == "":
                print("  This field is required.")
                continue
            return raw
        ok, message = validator(raw)
        if ok:
            return raw
        print(f"  Invalid input: {message}")


def ask_password(label, validator=None, optional=False, confirm=False):
    """Prompt for a password (hidden input). Returns the raw password."""
    while True:
        raw = getpass.getpass(f"{label}: ")
        if raw == CANCEL_TOKEN:
            raise CancelOperation()
        if raw == "" and optional:
            return ""
        if validator is not None:
            ok, message = validator(raw)
            if not ok:
                print(f"  Invalid input: {message}")
                continue
        elif raw == "":
            print("  This field is required.")
            continue
        if confirm:
            again = getpass.getpass("Confirm password: ")
            if again != raw:
                print("  Passwords do not match. Please try again.")
                continue
        return raw


def confirm(message):
    answer = input(f"{message} [y/N]: ").strip().lower()
    return answer in ("y", "yes")


def pause():
    input("\nPress Enter to continue...")


def notice(message):
    print(f"\n  {message}")
    pause()


def report(ok, message):
    print(f"\n  [{'SUCCESS' if ok else 'FAILED'}] {message}")
    pause()


def run_menu(title, options, help_text="", root=False, back_label="Back"):
    """Run a menu loop.

    options: list of (number_key, shortcut_letter, label, handler).
    Returns when the user chooses 0 (back/exit) or when a child menu returns.
    """
    while True:
        print_title(title)
        for key, shortcut, label, _handler in options:
            tag = f"  [{shortcut}]" if shortcut else ""
            print(f"  {key}. {label}{tag}")
        print(f"  0. {'Exit' if root else back_label}    h. Help    m. Main menu")
        choice = input("Select an option: ").strip().lower()
        if choice == "0":
            return
        if choice == "m":
            if root:
                print("  You are already at the main menu.")
                continue
            raise GoToMain()
        if choice in ("h", "?"):
            print()
            print(help_text or "No help is available for this menu.")
            pause()
            continue
        handler = None
        for key, shortcut, _label, func in options:
            if choice == key or (shortcut and choice == shortcut):
                handler = func
                break
        if handler is None:
            print("  Invalid option. Please try again.")
            continue
        try:
            handler()
        except CancelOperation:
            print("\n  Operation cancelled.")
            pause()
        except GoToMain:
            if root:
                print("\n  Returned to the main menu.")
                continue
            raise
        except (KeyboardInterrupt, EOFError):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{title}: {exc.__class__.__name__}: {exc}")
            print("\n  An unexpected error occurred. The operation was not completed.")
            pause()
