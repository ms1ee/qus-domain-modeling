"""Reusable console widgets: prompts, validated input, confirmation, tables and menus."""
import getpass

BACK_TOKEN = "/back"


class ExitProgram(Exception):
    """Raised when standard input is closed so the program can exit cleanly."""


def prompt(message):
    try:
        return input(message).strip()
    except EOFError:
        raise ExitProgram()


def ask(message, validator_fn):
    """Ask until validator_fn(value) is valid. Returns None when the user types /back."""
    while True:
        value = prompt(f"{message} (type {BACK_TOKEN} to cancel): ")
        if value.lower() == BACK_TOKEN:
            return None
        ok, error = validator_fn(value)
        if ok:
            return value
        print(f"  Invalid input: {error}")


def ask_secret(message):
    """Hidden password input. Returns None when the user types /back."""
    try:
        value = getpass.getpass(f"{message} (type {BACK_TOKEN} to cancel): ").strip()
    except EOFError:
        raise ExitProgram()
    return None if value.lower() == BACK_TOKEN else value


def ask_update(label, current, validator_fn):
    """Returns (cancelled, value). value None = keep current, "" = clear optional field."""
    shown = current if current not in (None, "") else "-"
    while True:
        value = prompt(f"{label} [current: {shown}] (Enter keeps, '-' clears, {BACK_TOKEN} cancels): ")
        if value.lower() == BACK_TOKEN:
            return True, None
        if value == "":
            return False, None
        if value == "-":
            return False, ""
        ok, error = validator_fn(value)
        if ok:
            return False, value
        print(f"  Invalid input: {error}")


def confirm(message):
    answer = prompt(f"{message} [y/N]: ").lower()
    return answer in ("y", "yes")


def pause():
    prompt("Press Enter to continue...")


def show_result(ok, message):
    print(("  [OK] " if ok else "  [Failed] ") + message)


def print_table(headers, rows):
    if not rows:
        print("  (no records)")
        return
    text_rows = [["" if value is None else str(value) for value in row] for row in rows]
    widths = [len(str(header)) for header in headers]
    for row in text_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    fmt = "  " + "  ".join("{:<" + str(width) + "}" for width in widths)
    print(fmt.format(*[str(h) for h in headers]))
    print("  " + "  ".join("-" * width for width in widths))
    for row in text_rows:
        print(fmt.format(*row))


class Menu:
    """Numbered menu with single-letter shortcut keys. Actions return None or 'logout'/'exit'."""

    def __init__(self, title):
        self.title = title
        self._options = []

    def add(self, key, shortcut, label, action):
        self._options.append((key, shortcut, label, action))

    def add_back(self, label="Back", shortcut="b"):
        self._options.append(("0", shortcut, label, None))

    def show(self):
        print(f"\n===== {self.title} =====")
        for key, shortcut, label, _ in self._options:
            print(f"  {key}. {label:<30} [{shortcut}]")

    def run(self):
        while True:
            self.show()
            choice = prompt("Choice (number or shortcut): ").lower()
            if choice in ("", "/back"):
                if choice == "/back":
                    return "back"
                continue
            match = None
            for option in self._options:
                if choice in (option[0], option[1]):
                    match = option
                    break
            if match is None:
                print("  Unknown choice. Enter a number shown in the menu or its shortcut key.")
                continue
            action = match[3]
            if action is None:
                return "back"
            result = action()
            if result in ("logout", "exit"):
                return result
