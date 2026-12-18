"""Console helpers: prompts, validation loops, menus and table output."""

import getpass

from utils.logger import log_error

CANCEL_TOKEN = "!cancel"


class MenuBack(Exception):
    """The user pressed the 'b' shortcut to go back one menu level."""


class ExitProgram(Exception):
    """The user asked to quit the program ('q' shortcut or exit option)."""


class ActionCancelled(Exception):
    """The user entered !cancel inside a form."""


def _read(prompt):
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitProgram()


def _cell(value):
    text = "" if value is None else str(value)
    return text if len(text) <= 40 else text[:37] + "..."


def print_title(title):
    line = "=" * 64
    print()
    print(line)
    print(f" {title}")
    print(line)


def print_menu(options, show_back=True):
    for key, label in options:
        print(f"  [{key}] {label}")
    hint = "  Shortcuts: [h] Help  [q] Quit"
    if show_back:
        hint += "  [b] Back"
    print(hint)


def choose(valid_keys, prompt="  Select an option: ", allow_back=True, help_callback=None):
    valid = {str(k).lower() for k in valid_keys}
    while True:
        raw = _read(prompt).strip().lower()
        if raw in valid:
            return raw
        if raw == "q":
            raise ExitProgram()
        if raw == "b" and allow_back:
            raise MenuBack()
        if raw == "h":
            if help_callback is not None:
                help_callback()
            else:
                print("  Enter the number of an option. Shortcuts: b = back, q = quit, h = help.")
            continue
        print(f"  Invalid option '{raw}'. Enter one of: {', '.join(sorted(valid))} (or h / q / b).")


def run_menu(title, options, handlers, allow_back=True, help_callback=None):
    """Generic menu loop. handlers maps each option key to a zero-argument callable."""
    keys = [key for key, _ in options]
    while True:
        print_title(title)
        print_menu(options, show_back=allow_back)
        try:
            choice = choose(keys, allow_back=allow_back, help_callback=help_callback)
        except MenuBack:
            return
        try:
            handlers[choice]()
        except ActionCancelled:
            print("  Action cancelled.")
        except (ExitProgram, MenuBack):
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error(f"menu:{title}", repr(exc))
            print("  [FAILED] An unexpected error occurred and the operation was aborted.")
            print("           Details were written to logs/system.log.")


def ask_text(prompt, default=None):
    """Ask for free text. Empty input returns the default when one is given."""
    has_default = default is not None and default != ""
    suffix = f" [{default}]" if has_default else ""
    raw = _read(f"  {prompt}{suffix}: ").strip()
    if raw == CANCEL_TOKEN:
        raise ActionCancelled()
    if raw == "" and has_default:
        return str(default)
    return raw


def ask_validated(prompt, check, required=True, default=None):
    """Ask until the input passes check(value) -> (bool, message). Returns None for blank optional input."""
    while True:
        raw = ask_text(prompt, default)
        if raw == "":
            if required:
                print("  Input error: this field cannot be empty.")
                continue
            return None
        ok, err = check(raw)
        if ok:
            return raw
        print(f"  Input error: {err}")


def ask_password(prompt, check=None, allow_empty=False):
    """Ask for a password without echo. Returns None for blank input when allow_empty is set."""
    while True:
        try:
            raw = getpass.getpass(f"  {prompt}: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitProgram()
        if raw == CANCEL_TOKEN:
            raise ActionCancelled()
        if raw == "" and allow_empty:
            return None
        if check is None:
            return raw
        ok, err = check(raw)
        if ok:
            return raw
        print(f"  Input error: {err}")


def confirm(message):
    """Critical-action confirmation: the user must type 'yes'."""
    raw = _read(f"  {message} Type 'yes' to confirm, anything else cancels: ").strip().lower()
    return raw == "yes"


def pause():
    _read("  Press Enter to continue...")


def print_message(ok, message):
    tag = "[SUCCESS]" if ok else "[FAILED]"
    print(f"  {tag} {message}")


def print_subtitle(text):
    print(f"\n  -- {text} --")


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    table = [[_cell(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in table:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    row_format = "  " + " | ".join(f"{{:<{width}}}" for width in widths)
    print(row_format.format(*[str(h) for h in headers]))
    print("  " + "-+-".join("-" * width for width in widths))
    for row in table:
        print(row_format.format(*row))
