"""Shared console helpers: prompts, validated input, menus, tables and confirmations."""
import getpass

from utils.logger import log_error


class QuitProgram(Exception):
    """Raised when input ends (Ctrl+C or EOF) so the program can exit cleanly."""


BACK_TOKENS = ("0", "q", "back")
HELP_TOKENS = ("h", "help", "?")
CELL_WIDTH_LIMIT = 40
HEADER_WIDTH = 64


def prompt(label=""):
    try:
        return input(label).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise QuitProgram()


def ask_password(label="Password"):
    """Read a password without echo. Returns the raw text (may be empty)."""
    try:
        return getpass.getpass(f"{label}: ")
    except (EOFError, KeyboardInterrupt):
        print()
        raise QuitProgram()


def ask_password_confirm(label, validate):
    """Ask for a new password twice. Blank input cancels and returns None."""
    while True:
        first = ask_password(f"{label} (blank to cancel)")
        if first == "":
            return None
        ok, error = validate(first)
        if not ok:
            print(f"  Invalid input: {error}")
            continue
        second = ask_password(f"Confirm {label.lower()}")
        if first != second:
            print("  The two passwords do not match. Please try again.")
            continue
        return first


def ask_text(label, validate=None, required=True, allow_cancel=True):
    """Prompt until the input is valid. Returns None if the user cancels with 0."""
    hint = " (0 to cancel)" if allow_cancel else ""
    while True:
        value = prompt(f"{label}{hint}: ")
        if allow_cancel and value == "0":
            return None
        if not value:
            if required:
                print("  Input cannot be empty. Please try again.")
                continue
            return ""
        if validate is not None:
            ok, error = validate(value)
            if not ok:
                print(f"  Invalid input: {error}")
                continue
        return value


def confirm(message):
    return prompt(f"{message} [y/N]: ").lower() in ("y", "yes")


def show_result(success, message):
    tag = "[SUCCESS]" if success else "[FAILED]"
    print(f"\n{tag} {message}\n")


def print_header(title):
    line = "=" * HEADER_WIDTH
    print(f"\n{line}\n{title.center(HEADER_WIDTH)}\n{line}")


def print_section(title):
    print(f"\n--- {title} ---")


def print_table(rows, columns):
    """Print dict rows as a plain-text table. columns is a list of (key, heading)."""
    if not rows:
        print("  (no records)")
        return
    widths = [len(heading) for _, heading in columns]
    rendered = []
    for row in rows:
        line = []
        for index, (key, _) in enumerate(columns):
            value = row.get(key)
            text = "-" if value is None or value == "" else str(value)
            if len(text) > CELL_WIDTH_LIMIT:
                text = text[:CELL_WIDTH_LIMIT - 2] + ".."
            line.append(text)
            widths[index] = max(widths[index], len(text))
        rendered.append(line)
    header = " | ".join(heading.ljust(width) for (_, heading), width in zip(columns, widths))
    print("  " + header)
    print("  " + "-" * len(header))
    for line in rendered:
        print("  " + " | ".join(text.ljust(width) for text, width in zip(line, widths)))


def choose(title, options, back_label="Back"):
    """Show a numbered/shortcut menu and return the chosen option key, or None for back.

    options: list of (shortcut_letter, label, key). Typing 'h' opens the help centre.
    """
    while True:
        print_header(title)
        for index, (shortcut, label, _) in enumerate(options, start=1):
            print(f"  {index:>2}. {label:<36} [{shortcut}]")
        print(f"   0. {back_label:<36} [q]")
        print(f"      {'Help':<36} [h]")
        raw = prompt("Select an option: ").lower()
        if raw in BACK_TOKENS:
            return None
        if raw in HELP_TOKENS:
            from cli.help_menu import show_help_menu

            show_help_menu()
            continue
        for index, (shortcut, _label, key) in enumerate(options, start=1):
            if raw == str(index) or raw == shortcut:
                return key
        print("  Unknown option. Use a number or the shortcut key shown in brackets.")


def pause():
    prompt("Press Enter to continue...")


def safe_call(func, *args, **kwargs):
    """Run a menu action; unexpected errors are logged and the menu keeps running."""
    try:
        return func(*args, **kwargs)
    except QuitProgram:
        raise
    except Exception as exc:  # keep the application alive on unexpected failures
        name = getattr(func, "__name__", "action")
        log_error("UI", f"{name} failed: {exc}")
        print("  [FAILED] An unexpected error occurred. Details were written to the system log.")
        return None
