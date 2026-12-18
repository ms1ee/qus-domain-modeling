"""Generic command menu supporting numbers, shortcut letters, back navigation and help."""
from ui.console import ExitRequested
from utils.logger import log_error


class Menu:
    """A menu of (number, shortcut, label, handler) options.

    A handler may return "exit" or "logout" to propagate a session signal to the caller.
    Choosing 0 (or the back key) returns back_signal.
    """

    def __init__(self, title, options, console, back_label="Back to previous menu",
                 back_signal=None, back_key=None, help_text=""):
        self.title = title
        self.options = options
        self.console = console
        self.back_label = back_label
        self.back_signal = back_signal
        self.back_key = back_key
        self.help_text = help_text

    def show(self):
        print(f"\n===== {self.title} =====")
        for number, shortcut, label, _handler in self.options:
            print(f"  [{number}] {label}  (shortcut: {shortcut})")
        back_hint = f"0 or {self.back_key}" if self.back_key else "0"
        print(f"  [{back_hint}] {self.back_label}")
        print("  Type ? for help.")

    def run(self):
        while True:
            self.show()
            choice = self.console.ask("Select: ").lower()
            if choice == "?":
                print(self.help_text or "No help is available for this menu.")
                continue
            if choice == "0" or (self.back_key and choice == self.back_key):
                return self.back_signal
            for number, shortcut, _label, handler in self.options:
                if choice in (number, shortcut):
                    result = self._invoke(handler)
                    if result in ("exit", "logout"):
                        return result
                    break
            else:
                print("Invalid option. Please try again (or type ? for help).")

    @staticmethod
    def _invoke(handler):
        try:
            return handler()
        except ExitRequested:
            raise
        except Exception as exc:  # keep the program running on unexpected errors
            log_error("menu", f"{type(exc).__name__}: {exc}")
            print("An unexpected error occurred. The operation was cancelled; see logs/system.log.")
            return None
