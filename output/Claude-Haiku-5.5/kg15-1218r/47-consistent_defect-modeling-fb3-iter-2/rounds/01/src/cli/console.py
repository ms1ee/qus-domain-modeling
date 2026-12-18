"""Console I/O helpers and a reusable multi-level menu framework."""

from utils.logger import log_error

BACK_TOKEN = "!back"
BACK_KEYS = ("0", "back")
BACK_RESULT = "back"


class ExitApplication(Exception):
    """Raised to leave the whole application."""


def read_line(prompt_text: str = "") -> str:
    try:
        return input(prompt_text)
    except (EOFError, KeyboardInterrupt):
        print()
        raise ExitApplication()


def ask(prompt_text: str, strip: bool = True) -> str | None:
    """Prompt for input. Returns None when the user types !back."""
    raw = read_line(f"{prompt_text} [{BACK_TOKEN} to cancel]: ")
    if raw.strip().lower() == BACK_TOKEN:
        return None
    return raw.strip() if strip else raw


def ask_valid(prompt_text: str, validate, strip: bool = True) -> str | None:
    """Prompt until the validator accepts the input. Returns None if cancelled."""
    while True:
        raw = ask(prompt_text, strip=strip)
        if raw is None:
            return None
        ok, message = validate(raw)
        if ok:
            return raw
        print(f"  ! {message} Please try again.")


def ask_optional(prompt_text: str, validate, strip: bool = True) -> str | None:
    """Prompt for an optional value. Empty input returns "". None means cancelled."""
    while True:
        raw = read_line(f"{prompt_text} [Enter to skip, {BACK_TOKEN} to cancel]: ")
        if raw.strip().lower() == BACK_TOKEN:
            return None
        if raw.strip() == "":
            return ""
        value = raw.strip() if strip else raw
        ok, message = validate(value)
        if ok:
            return value
        print(f"  ! {message} Please try again.")


def confirm(question: str) -> bool:
    """Ask a yes/no question for critical operations."""
    while True:
        answer = read_line(f"{question} [y/n]: ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no", BACK_TOKEN):
            return False
        print("  ! Please answer 'y' or 'n'.")


def pause() -> None:
    read_line("\nPress Enter to continue...")


def print_section(title: str) -> None:
    print()
    print("-" * 64)
    print(f" {title}")
    print("-" * 64)


def _cell(value, max_width: int) -> str:
    text = "-" if value is None or value == "" else str(value)
    return text if len(text) <= max_width else text[: max_width - 3] + "..."


def print_table(rows: list[dict], columns: list[tuple[str, str]], max_width: int = 28) -> None:
    """Render dictionaries as an aligned text table. columns: [(key, header), ...]."""
    if not rows:
        print("  (no records found)")
        return
    headers = [label for _, label in columns]
    data = [[_cell(row.get(key), max_width) for key, _ in columns] for row in rows]
    widths = [max([len(header)] + [len(line[i]) for line in data]) for i, header in enumerate(headers)]
    print("  " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)))
    print("  " + "-+-".join("-" * w for w in widths))
    for line in data:
        print("  " + " | ".join(c.ljust(w) for c, w in zip(line, widths)))


class MenuItem:
    def __init__(self, key: str, shortcut: str | None, label: str, action) -> None:
        self.key = key
        self.shortcut = shortcut
        self.label = label
        self.action = action


class Menu:
    """A menu screen. Actions returning BACK_RESULT close the menu."""

    def __init__(self, title: str, items: list[MenuItem], back_label: str = "Back") -> None:
        self.title = title
        self.items = list(items)
        self.back_label = back_label

    def _find(self, choice: str) -> MenuItem | None:
        for item in self.items:
            if choice == item.key or (item.shortcut and choice == item.shortcut):
                return item
        return None

    def show(self) -> None:
        print()
        print("=" * 64)
        print(f" {self.title}")
        print("=" * 64)
        for item in self.items:
            shortcut = f"  (shortcut: {item.shortcut})" if item.shortcut else ""
            print(f"  [{item.key}] {item.label}{shortcut}")
        if self._find("0") is None:
            print(f"  [0] {self.back_label}")
        print("  [?] Show shortcut keys")

    def show_shortcuts(self) -> None:
        print_section("Shortcut keys")
        for item in self.items:
            print(f"  {item.key:<3} or {item.shortcut or '-':<3} -> {item.label}")
        print(f"  0   or back -> {self.back_label}")
        print(f"  At any input prompt, type {BACK_TOKEN} to cancel the current operation.")

    def run(self) -> None:
        while True:
            self.show()
            choice = read_line("Select an option: ").strip().lower()
            if choice == "?":
                self.show_shortcuts()
                continue
            if choice == "":
                continue
            item = self._find(choice)
            if item is None:
                if choice in BACK_KEYS:
                    return
                print("  ! Invalid option. Choose a number from the menu or type '?' for shortcuts.")
                continue
            try:
                result = item.action()
            except ExitApplication:
                raise
            except Exception as exc:  # Keep the program running on unexpected errors.
                log_error("MENU", f"{type(exc).__name__}: {exc}")
                print("  ! An unexpected error occurred. The operation was cancelled; the system is still running.")
                continue
            if result == BACK_RESULT:
                return
