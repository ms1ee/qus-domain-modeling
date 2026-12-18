"""Console helpers: printing, prompts, validated input, confirmations and menus."""
import getpass

from utils.logger import log_error

CANCEL_TOKEN = "0"
WIDTH = 64


class MenuExit(Exception):
    """Leave the current logged-in menu (used by logout)."""


class ExitApplication(Exception):
    """Terminate the program."""


def print_header(title: str) -> None:
    print("\n" + "=" * WIDTH)
    print(title.center(WIDTH))
    print("=" * WIDTH)


def print_info(message: str) -> None:
    print(f"[INFO] {message}")


def print_success(message: str) -> None:
    print(f"[OK] {message}")


def print_error(message: str) -> None:
    print(f"[ERROR] {message}")


def prompt(text: str = "") -> str:
    """Read a line of input. End of input leaves the program gracefully."""
    try:
        return input(text).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def read_secret(text: str) -> str:
    """Read a password without echoing it."""
    try:
        return getpass.getpass(text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def pause() -> None:
    prompt("Press Enter to continue...")


def confirm(message: str) -> bool:
    """Ask for explicit confirmation of a critical action."""
    answer = prompt(f"{message} Type 'yes' to confirm, anything else cancels: ")
    return answer.lower() == "yes"


def ask_valid(label, validate_fn, optional=False, secret=False):
    """Prompt until the value passes validate_fn.

    Returns the entered text, "" for a skipped optional field, or None when cancelled (0).
    """
    hint = " (Enter to skip)" if optional else ""
    while True:
        text = f"{label}{hint} [0 = cancel]: "
        raw = read_secret(text) if secret else prompt(text)
        if raw == CANCEL_TOKEN:
            return None
        if optional and raw == "":
            return ""
        ok, message = validate_fn(raw)
        if ok:
            return raw.strip()
        print_error(message)


def _cell(value) -> str:
    return "" if value is None else str(value)


def _fit(text: str, width: int) -> str:
    return text[:width].ljust(width)


def print_table(rows, columns) -> None:
    """Print dictionaries as a table. columns: list of (key, title)."""
    if not rows:
        print("  (no records)")
        return
    widths = []
    for key, title in columns:
        width = len(title)
        for row in rows:
            width = max(width, len(_cell(row.get(key))))
        widths.append(min(width, 32))
    header = " | ".join(_fit(title, w) for (_, title), w in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        print(" | ".join(_fit(_cell(row.get(key)), w) for (key, _), w in zip(columns, widths)))


def show_shortcut_help() -> None:
    print_header("Shortcut Keys")
    print("  Numbers 1..n     select the listed option")
    print("  Letters          each option has a shortcut letter shown in brackets")
    print("  0                go back to the previous menu (or exit at the top level)")
    print("  h                show this shortcut help")
    print("  0 at a prompt    cancel the current input operation")


def run_menu(title: str, options, back_label: str = "Back") -> None:
    """Display a menu until the user goes back.

    options: list of (shortcut_letter, label, handler).
    MenuExit and ExitApplication raised by handlers propagate to the caller.
    """
    while True:
        print_header(title)
        for index, (shortcut, label, _handler) in enumerate(options, start=1):
            print(f"  [{index}] {label} (shortcut: {shortcut})")
        print(f"  [0] {back_label}")
        print("  Type 'h' for shortcut help")
        choice = prompt("Choose an option: ").lower()
        if choice == "0":
            return
        if choice == "":
            continue
        if choice == "h":
            show_shortcut_help()
            continue
        selected = None
        if choice.isdigit():
            index = int(choice)
            if 1 <= index <= len(options):
                selected = options[index - 1]
        else:
            for option in options:
                if option[0] == choice:
                    selected = option
                    break
        if selected is None:
            print_error("Invalid option. Please try again.")
            continue
        _run_handler(selected[2])


def _run_handler(handler) -> None:
    try:
        handler()
    except (MenuExit, ExitApplication):
        raise
    except Exception as exc:  # keep the program running on unexpected errors
        log_error("menu_handler", f"{type(exc).__name__}: {exc}")
        print_error("An unexpected error occurred. The operation was cancelled.")
