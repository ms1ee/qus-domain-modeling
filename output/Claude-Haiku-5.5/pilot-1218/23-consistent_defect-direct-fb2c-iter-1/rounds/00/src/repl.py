"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only debug mode (shows repr of parsed expressions)
"""

import sys

from src.expr import global_env
from src.reader import read

_ERROR_TITLES = (
    (SyntaxError, "语法错误"),
    (NameError, "名称错误"),
    (TypeError, "类型错误"),
    (ZeroDivisionError, "除零错误"),
    (RecursionError, "递归错误"),
)

USAGE = "用法: python -m src.repl [--read]"


def _setup_readline():
    try:
        import readline  # noqa: F401  (enables history and line editing)
    except ImportError:
        pass


def _error_title(exc):
    for exc_type, title in _ERROR_TITLES:
        if isinstance(exc, exc_type):
            return title
    return "运行时错误"


class REPL:
    """Interactive programming environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def evaluate(self, line):
        """Parse and (unless read-only) evaluate a line; return the display text."""
        expr = read(line)
        if self.read_only:
            return repr(expr)
        value = expr.eval(self.env)
        if value is None:
            raise NameError("表达式包含未定义的名称 (undefined name)")
        return str(value)

    def report(self, line, exc):
        """Print a formatted error message."""
        print(f"错误[{_error_title(exc)}]: {exc}")
        offset = getattr(exc, "offset", None) if isinstance(exc, SyntaxError) else None
        if offset:
            print(line)
            print(" " * max(offset - 1, 0) + "^")

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        _setup_readline()
        mode = "调试模式(只读解析)" if self.read_only else "求值模式"
        print(f"PyCombinator 解释器 - {mode}")
        print("输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                print(self.evaluate(line))
            except KeyboardInterrupt:
                print("\n已中断当前输入的处理")
            except Exception as exc:  # noqa: BLE001 - report every failure to the user
                self.report(line, exc)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(USAGE)
            return 1
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
