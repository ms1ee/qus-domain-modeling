"""Console helpers: prompts, validation loops, confirmations, tables and menus."""
from utils.logger import log_error


class InputAborted(Exception):
    """Raised when standard input is closed or interrupted."""


def ask(prompt: str = "> ") -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise InputAborted()


def ask_validated(label, validator_fn, required=True, allow_cancel=True):
    """Prompt until the input passes validator_fn.

    Returns the stripped value, "" for an optional empty answer, or None when
    the user cancels by typing 'b'.
    """
    suffix = " (b to cancel)" if allow_cancel else ""
    while True:
        value = ask(f"{label}{suffix}: ")
        if allow_cancel and value.lower() == "b":
            return None
        if value == "" and not required:
            return ""
        ok, err = validator_fn(value)
        if ok:
            return value
        print(f"  ! {err}")


def optional(validator_fn):
    """Wrap a validator so that an empty value is accepted."""
    return lambda value: (True, "") if not str(value or "").strip() else validator_fn(value)


def confirm(message: str) -> bool:
    return ask(f"{message} [y/N]: ").lower() in ("y", "yes")


def show_result(ok: bool, message: str) -> None:
    print(f"  [OK] {message}" if ok else f"  [ERROR] {message}")


def print_header(title: str) -> None:
    print()
    print("=" * 64)
    print(title.center(64))
    print("=" * 64)


def _cell(value) -> str:
    if value is None or value == "":
        return "-"
    return str(value)


def print_table(rows, columns) -> None:
    """Print a list of dicts as an aligned table. columns: [(key, header), ...]"""
    if not rows:
        print("  (no records)")
        return
    headers = [header for _, header in columns]
    cells = [[_cell(row.get(key)) for key, _ in columns] for row in rows]
    widths = [min(max(len(headers[i]), *(len(r[i]) for r in cells)), 40) for i in range(len(columns))]

    def fmt(values):
        return "  " + " | ".join(v[:w].ljust(w) for v, w in zip(values, widths))

    print(fmt(headers))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in cells:
        print(fmt(row))


def run_menu(title, options, exit_label="Back") -> None:
    """Show a menu and dispatch choices until the user goes back.

    options: list of (key, shortcut, label, action). Choosing '0' or 'q' returns.
    Exceptions from actions are logged and reported; the menu keeps running.
    """
    while True:
        print_header(title)
        for key, shortcut, label, _ in options:
            print(f"  [{key}] {label}  (shortcut: {shortcut})")
        print(f"  [0] {exit_label}  (shortcut: q)")
        choice = ask("Select an option: ").lower()
        if choice in ("0", "q"):
            return
        for key, shortcut, _, action in options:
            if choice in (key.lower(), shortcut.lower()):
                try:
                    action()
                except InputAborted:
                    raise
                except Exception as exc:  # keep the program running
                    log_error("MENU_ACTION", f"{title}: {exc!r}")
                    print("  [ERROR] An unexpected error occurred. The operation was not completed.")
                break
        else:
            print("  ! Invalid option. Enter a number or shortcut key shown above, or type 'h' for help.")
