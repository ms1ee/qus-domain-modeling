"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None

from src.expr import Name, global_env
from src.reader import read

USAGE = "用法: python -m src.repl [--read]"

WELCOME = (
    "PyCombinator 解释器\n"
    "输入表达式后回车即可求值，按 Ctrl-D 或 Ctrl-C 退出。\n"
    "使用 --read 参数可进入只读调试模式（显示表达式的 repr）。"
)

_ERROR_LABELS = (
    (SyntaxError, "语法错误"),
    (NameError, "名称错误"),
    (TypeError, "类型错误"),
    (ZeroDivisionError, "运算错误"),
)


def _label(exc):
    for cls, label in _ERROR_LABELS:
        if isinstance(exc, cls):
            return label
    return "运行时错误"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "> "
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        print(WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = self._parse(line)
        except SyntaxError as exc:
            self._report(exc)
            return
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
            if value is None:
                raise NameError(f"name '{expr.string}' is not defined")
            print(value)
        except Exception as exc:  # report all runtime errors to the user
            self._report(exc)

    def _parse(self, line):
        sys.stdout.write("解析中...")
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write("\r" + " " * 12 + "\r")
            sys.stdout.flush()

    @staticmethod
    def _report(exc):
        print(f"{_label(exc)}: {exc}")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    for arg in args:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"无效参数 '{arg}'")
            print(USAGE)
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
