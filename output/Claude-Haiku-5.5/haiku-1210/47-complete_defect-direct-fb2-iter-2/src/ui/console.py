"""Low-level console helpers: prompts, validation, confirmation and tables."""
import getpass


class BackToMenu(Exception):
    """Raised when the user types 'b' to return to the previous menu."""


class GoHome(Exception):
    """Raised when the user types 'm' to return to the main menu."""


class Console:
    LINE = "=" * 64

    def __init__(self):
        self.help_handler = None

    def header(self, title):
        print()
        print(self.LINE)
        print(f" {title}")
        print(self.LINE)

    def show_menu(self, title, options):
        self.header(title)
        for key, label in options:
            print(f"  [{key}] {label}")
        print("-" * 64)
        print("  Shortcuts: [b] back   [m] main menu   [h] help")

    def _show_help(self):
        if self.help_handler is not None:
            self.help_handler()

    def ask(self, prompt, validator_fn=None, optional=False):
        """Prompt until valid input is given. Handles the b / m / h shortcuts."""
        while True:
            raw = input(f"{prompt}: ").strip()
            low = raw.lower()
            if low == "b":
                raise BackToMenu()
            if low == "m":
                raise GoHome()
            if low == "h":
                self._show_help()
                continue
            if not raw:
                if optional:
                    return ""
                print("  [!] This field cannot be empty. Enter a value, or 'b' to go back.")
                continue
            if validator_fn is not None:
                ok, err = validator_fn(raw)
                if not ok:
                    print(f"  [!] {err}")
                    continue
            return raw

    def ask_password(self, prompt):
        """Read a password without echoing it (falls back to plain input if unavailable)."""
        try:
            return getpass.getpass(f"{prompt}: ")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:
            return input(f"{prompt}: ")

    def confirm(self, message) -> bool:
        answer = input(f"  [?] {message} Type 'yes' to confirm: ").strip().lower()
        return answer == "yes"

    def show_result(self, ok, message):
        status = "OK" if ok else "ERROR"
        print(f"  [{status}] {message}")

    def print_dict(self, pairs):
        for label, value in pairs:
            shown = "-" if value is None or value == "" else value
            print(f"  {label:<18}: {shown}")

    def _cell(self, value):
        if value is None or value == "":
            return "-"
        text = str(value)
        return text if len(text) <= 30 else text[:27] + "..."

    def print_table(self, rows, columns, empty_message="No records found."):
        if not rows:
            print(f"  {empty_message}")
            return
        table = [[self._cell(row.get(key)) for key, _ in columns] for row in rows]
        widths = []
        for index, (_, label) in enumerate(columns):
            widths.append(max([len(label)] + [len(line[index]) for line in table]))
        header = "  ".join(label.ljust(widths[i]) for i, (_, label) in enumerate(columns))
        print("  " + header)
        print("  " + "  ".join("-" * width for width in widths))
        for line in table:
            print("  " + "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(line)))
