"""Console helpers: validated prompts, confirmations and table printing."""
import getpass


class ExitRequested(Exception):
    """Raised when the user closes the input stream or presses Ctrl+C at the top level."""


def _text(value):
    return "" if value is None else str(value)


def _fit(value, width):
    text = _text(value)
    if len(text) > width:
        text = text[: width - 3] + "..." if width > 3 else text[:width]
    return text.ljust(width)


class Console:
    """Wraps all terminal input and output."""

    def ask(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitRequested()

    def ask_valid(self, label, validate, allow_empty=False):
        """Prompt until the value passes `validate`. Returns the text, "" when skipped, or None on 'cancel'."""
        while True:
            value = self.ask(f"{label}: ")
            if value.lower() == "cancel":
                return None
            if allow_empty and value == "":
                return ""
            ok, error = validate(value)
            if ok:
                return value
            print(f"  Invalid input: {error}")

    def ask_password(self, label):
        try:
            return getpass.getpass(f"{label}: ")
        except (EOFError, KeyboardInterrupt):
            print()
            raise ExitRequested()
        except Exception:
            return self.ask(f"{label}: ")

    def confirm(self, message):
        answer = self.ask(f"{message} Type 'yes' to confirm: ")
        return answer.lower() == "yes"

    def show_result(self, result):
        ok, message = result
        print(("\nSUCCESS: " if ok else "\nERROR: ") + message)

    def print_table(self, rows, columns):
        """Print rows as a text table. columns: list of (key, header)."""
        if not rows:
            print("  (no records)")
            return
        widths = []
        for key, header in columns:
            width = len(header)
            for row in rows:
                width = max(width, min(len(_text(row.get(key))), 30))
            widths.append(width)
        header_line = "  ".join(header.ljust(width) for (_key, header), width in zip(columns, widths))
        print(header_line)
        print("-" * len(header_line))
        for row in rows:
            print("  ".join(_fit(row.get(key), width) for (key, _header), width in zip(columns, widths)))
