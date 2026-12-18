"""Console helpers: validated prompts, confirmations, tables and the generic menu engine."""
import getpass

from services.auth_service import auth_service
from utils.logger import log_error

BACK_COMMAND = "/back"
BACK_TOKENS = ("0", "back", "exit", "quit")
HELP_TOKENS = ("?", "help")
WIDTH = 72

DEFAULT_MENU_HELP = [
    "Type the option number or its shortcut letter, then press Enter.",
    "0 returns to the previous menu.",
    "At any data-entry prompt, type /back to cancel the current form.",
    "Shortcut letters are case-insensitive. Type ? to show this help again.",
]


class BackToMenu(Exception):
    """Raised when the user cancels the current form (/back or Ctrl+C)."""


class ExitProgram(Exception):
    """Raised when the input stream ends and the program must stop."""


def line(char="-"):
    print(char * WIDTH)


def title(text):
    line("=")
    print(str(text).center(WIDTH))
    line("=")


def section(text):
    print()
    print(f"--- {text} ---")


def success(message):
    print(f"[OK] {message}")


def error(message):
    print(f"[ERROR] {message}")


def info(message):
    print(f"[INFO] {message}")


def report(ok, message):
    if ok:
        success(message)
    else:
        error(message)


def read_line(prompt_text):
    try:
        return input(prompt_text)
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise BackToMenu()


def read_secret(prompt_text):
    try:
        return getpass.getpass(prompt_text)
    except EOFError:
        raise ExitProgram()
    except KeyboardInterrupt:
        print()
        raise BackToMenu()
    except Exception:  # getpass unavailable in some IDEs
        return read_line(prompt_text)


def ask(label, validator_fn=None, optional=False, secret=False):
    """Prompt until a valid value is entered. Returns None for skipped optional fields."""
    hint = " (optional, Enter to skip)" if optional else ""
    while True:
        raw = read_secret(f"{label}{hint}: ") if secret else read_line(f"{label}{hint}: ")
        raw = raw or ""
        if not secret and raw.strip() == BACK_COMMAND:
            raise BackToMenu()
        if not raw.strip():
            if optional:
                return None
            error(f"{label} cannot be empty. Type {BACK_COMMAND} to cancel.")
            continue
        value = raw if secret else raw.strip()
        if validator_fn is not None:
            ok, message = validator_fn(value)
            if not ok:
                error(message)
                continue
        return value


def confirm(message):
    raw = read_line(f"{message} Type 'yes' to confirm, anything else to cancel: ")
    return raw.strip().lower() == "yes"


def require_admin():
    if auth_service.is_admin():
        return True
    error("Administrator privileges are required for this function.")
    return False


def _cell(value):
    return "" if value is None else str(value)


def print_table(rows, columns):
    """Print rows as an aligned table. columns is a list of (key, header) pairs."""
    if not rows:
        info("No records found.")
        return
    widths = []
    for key, header in columns:
        longest = max([len(_cell(row.get(key))) for row in rows] + [len(header)])
        widths.append(min(longest, 35))
    fmt = "  ".join(f"{{:<{width}}}" for width in widths)
    print(fmt.format(*[header for _, header in columns]))
    print(fmt.format(*["-" * width for width in widths]))
    for row in rows:
        values = []
        for (key, _), width in zip(columns, widths):
            text = _cell(row.get(key))
            if len(text) > width:
                text = text[: width - 3] + "..." if width > 3 else text[:width]
            values.append(text)
        print(fmt.format(*values))


class MenuItem:
    def __init__(self, number, shortcut, label, action):
        self.number = number
        self.shortcut = shortcut.lower()
        self.label = label
        self.action = action


def run_action(action, context):
    """Run a menu action, converting unexpected exceptions into friendly messages."""
    try:
        action()
    except BackToMenu:
        info("Operation cancelled.")
    except ExitProgram:
        raise
    except Exception as exc:  # noqa: BLE001 - the program must keep running
        log_error("MENU", f"{context}: {exc}")
        error("An unexpected problem occurred. The operation was stopped; details are in logs/system.log.")


class Menu:
    """A numbered menu with shortcut keys. Runs until the user chooses the back option."""

    def __init__(self, title_text, items, back_label="Back", help_lines=None):
        self.title_text = title_text
        self.items = items
        self.back_label = back_label
        self.help_lines = help_lines or DEFAULT_MENU_HELP

    def _find(self, token):
        for item in self.items:
            if token == item.number or token == item.shortcut:
                return item
        return None

    def render(self):
        title(self.title_text)
        for item in self.items:
            print(f"  [{item.number}] {item.label:<36} shortcut: {item.shortcut}")
        print(f"  [0] {self.back_label}")
        print("  [?] Help")
        line()

    def run(self):
        while True:
            self.render()
            token = read_line("Select an option: ").strip().lower()
            if token in BACK_TOKENS:
                return
            if token in HELP_TOKENS:
                section("Help")
                for text in self.help_lines:
                    print(f"  - {text}")
                continue
            if not token:
                continue
            item = self._find(token)
            if item is None:
                error("Unknown option. Enter a number or a shortcut letter shown in the menu.")
                continue
            run_action(item.action, self.title_text)
