"""Reusable console helpers: validated prompts, confirmations, tables and multi-level menus."""
import getpass

from utils.logger import log_error

CANCEL_WORD = "/b"
RESERVED_KEYS = ("0", "b", "?")


class ExitProgram(Exception):
    """Raised when the user ends the session (end of input or Ctrl+C)."""


def prompt(message=""):
    try:
        return input(message).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def ask_text(label, validate=None, optional=False):
    """Ask for text with real-time validation. Returns the text, '' when an optional field is skipped,
    or None when the user cancels with /b."""
    hint = f"[{CANCEL_WORD}=cancel" + (", Enter=skip" if optional else "") + "]"
    while True:
        raw = prompt(f"{label} {hint}: ")
        if raw.lower() == CANCEL_WORD:
            return None
        if raw == "":
            if optional:
                return ""
            print("  Input cannot be empty. Please try again.")
            continue
        if validate is not None:
            ok, err = validate(raw)
            if not ok:
                print(f"  Invalid input: {err}")
                continue
        return raw


def ask_password(label="Password", allow_empty=False):
    """Read a hidden password. Returns None when cancelled with /b."""
    while True:
        try:
            raw = getpass.getpass(f"{label} [{CANCEL_WORD}=cancel]: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitProgram()
        if raw == CANCEL_WORD:
            return None
        if raw == "" and not allow_empty:
            print("  Password cannot be empty. Please try again.")
            continue
        return raw


def ask_yes_no(question):
    while True:
        answer = prompt(f"{question} [y/n]: ").lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", ""):
            return False
        print("  Please answer y or n.")


def confirm_action(question):
    """Critical operations require the user to type 'yes'."""
    print(f"  WARNING: {question}")
    return prompt("  Type 'yes' to confirm, or anything else to cancel: ").lower() == "yes"


def pause():
    prompt("Press Enter to continue...")


def print_title(title):
    line = "=" * max(len(title) + 4, 40)
    print(f"\n{line}\n  {title}\n{line}")


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    texts = [[("-" if value is None or value == "" else str(value))[:40] for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in texts:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    header_line = "  " + "  ".join(header.ljust(widths[i]) for i, header in enumerate(headers))
    print(header_line)
    print("  " + "  ".join("-" * widths[i] for i in range(len(headers))))
    for row in texts:
        print("  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))


def run_menu(title, options, back_label="Back", help_handler=None):
    """Display a menu and dispatch the selected option until the user goes back.

    options: list of (number_key, shortcut_letter, label, handler).
    The user may type the number or the shortcut letter. '0' or 'b' returns,
    '?' shows help when a help handler is provided.
    """
    while True:
        print_title(title)
        for key, shortcut, label, _ in options:
            hint = f" [{shortcut}]" if shortcut else ""
            print(f"  {key}. {label}{hint}")
        print(f"  0. {back_label} [b]")
        if help_handler is not None:
            print("  ?. Help")
        choice = prompt("Select an option: ").lower()
        if choice in ("0", "b"):
            return
        if choice == "?" and help_handler is not None:
            help_handler()
            continue
        selected = None
        for item in options:
            if choice == item[0] or (item[1] and choice == item[1]):
                selected = item
                break
        if selected is None:
            print("  Invalid option. Enter a number or a shortcut key shown in brackets.")
            continue
        try:
            selected[3]()
        except ExitProgram:
            raise
        except Exception as exc:
            log_error(f"menu:{title}", repr(exc))
            print("  An unexpected error occurred. The operation was cancelled; details were written to the log.")
