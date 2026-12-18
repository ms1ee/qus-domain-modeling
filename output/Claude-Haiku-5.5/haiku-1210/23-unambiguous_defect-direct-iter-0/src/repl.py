"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only mode, shows the Python repr of expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.buffer import Buffer
from src.reader import tokenize, read_expr
from src.expr import global_env, evaluate

INCOMPLETE_MESSAGE = "Incomplete expression"


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...          "
        self.read_only = read_only
        self.env = global_env.copy()

    def parse_line(self, text):
        """Parse text into one expression; return None for blank input."""
        src = Buffer(tokenize(text))
        if not src.has_more():
            return None
        expr = read_expr(src)
        if src.has_more():
            raise SyntaxError(f"'{src.current()}' is unexpected after the expression")
        return expr

    def execute(self, text):
        """Parse and (unless in read-only mode) evaluate text.

        Returns the string to display, or None if there is nothing to show.
        """
        expr = self.parse_line(text)
        if expr is None:
            return None
        if self.read_only:
            return repr(expr)
        value = evaluate(expr, self.env)
        return str(value)

    @staticmethod
    def format_error(exc):
        """Return a formatted, human-readable error message."""
        if isinstance(exc, SyntaxError):
            return f"语法错误: {exc}"
        if isinstance(exc, NameError):
            return f"名称错误: {exc}"
        if isinstance(exc, TypeError):
            return f"类型错误: {exc}"
        if isinstance(exc, RecursionError):
            return "运行时错误: 递归深度超出限制"
        if isinstance(exc, ZeroDivisionError):
            return f"运行时错误: 除数不能为零 ({exc})"
        return f"运行时错误: {exc}"

    def _print_banner(self):
        mode = "只读调试模式" if self.read_only else "求值模式"
        print(f"PyCombinator 交互环境 ({mode})")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

    def run(self):
        """Start the interactive loop until the user exits."""
        self._print_banner()
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            pending.append(line)
            text = "\n".join(pending)
            if not text.strip():
                pending = []
                continue

            try:
                output = self.execute(text)
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE_MESSAGE:
                    continue
                pending = []
                print(self.format_error(exc))
                continue
            except KeyboardInterrupt:
                pending = []
                print("\n已中断本次输入")
                continue
            except Exception as exc:
                pending = []
                print(self.format_error(exc))
                continue

            pending = []
            if output is not None:
                print(output)


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数: {arg}\n用法: python -m src.repl [--read]")
            return 2
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 10000))
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
