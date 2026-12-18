"""Console helpers shared by the application menus."""


class Console:
    """Thin wrapper around input/print so menus can be driven by any I/O."""

    def __init__(self, input_func=None, output=None):
        self._input = input_func or input
        self._output = output or print

    def input(self, prompt=""):
        return self._input(prompt)

    def print(self, text=""):
        self._output(text)


def read_text(console, prompt):
    return (console.input(prompt) or "").strip()


def read_choice(console, prompt, valid_choices):
    """Repeat until the user enters one of valid_choices; returns it as a string."""
    valid = [str(c) for c in valid_choices]
    while True:
        raw = read_text(console, prompt)
        if raw in valid:
            return raw
        console.print(f"输入无效，请输入 {', '.join(valid)} 中的数字。")


def format_time(ts):
    import time

    if ts is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
