"""Console input/output helpers shared by all menus."""
import getpass
import sys

CANCEL_TOKEN = "/back"


class CancelOperation(Exception):
    """Raised when the user types /back inside a prompt."""


class ExitRequested(Exception):
    """Raised when the user asks to leave the program."""


class Console:
    """Wraps input() with cancellation, validation loops and simple table output."""

    def read(self, prompt):
        try:
            raw = input(prompt)
        except EOFError:
            raise ExitRequested()
        except KeyboardInterrupt:
            print()
            raise ExitRequested()
        text = raw.strip()
        if text.lower() == CANCEL_TOKEN:
            raise CancelOperation()
        return text

    def read_password(self, label):
        prompt = f"{label}: "
        try:
            if sys.stdin is not None and sys.stdin.isatty():
                return getpass.getpass(prompt)
            return input(prompt)
        except EOFError:
            raise ExitRequested()
        except KeyboardInterrupt:
            print()
            raise ExitRequested()

    def ask(self, label, validator_fn=None, allow_empty=False):
        """Prompt until the value passes validator_fn (returns (bool, message))."""
        while True:
            text = self.read(f"{label}: ")
            if not text:
                if allow_empty:
                    return ""
                print("  ! This field cannot be empty. Type /back to cancel.")
                continue
            if validator_fn is None:
                return text
            ok, message = validator_fn(text)
            if ok:
                return text
            print(f"  ! {message} (type /back to cancel)")

    def confirm(self, message):
        answer = self.read(f"{message} [y/N]: ").lower()
        return answer in ("y", "yes")

    def pause(self):
        try:
            input("Press Enter to continue...")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitRequested()

    def show_result(self, ok, message):
        print(f"\n[SUCCESS] {message}" if ok else f"\n[ERROR] {message}")

    def show_fields(self, record, fields):
        """Print selected fields of a record as 'label: value' lines."""
        for key, label in fields:
            value = record.get(key)
            print(f"  {label:<14}: {'-' if value is None else value}")

    def print_rows(self, rows, columns, headers=None):
        if not rows:
            print("  (no records found)")
            return
        headers = headers or columns

        def cell(value, limit=32):
            text = "-" if value is None else str(value)
            return text if len(text) <= limit else text[:limit - 3] + "..."

        widths = []
        for column, header in zip(columns, headers):
            width = len(header)
            for row in rows:
                width = max(width, len(cell(row.get(column))))
            widths.append(width)
        line = " | ".join(h.ljust(w) for h, w in zip(headers, widths))
        print("  " + line)
        print("  " + "-" * len(line))
        for row in rows:
            print("  " + " | ".join(cell(row.get(c)).ljust(w) for c, w in zip(columns, widths)))
        print(f"  Total: {len(rows)} record(s)")


console = Console()
