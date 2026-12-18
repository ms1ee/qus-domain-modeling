"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = '> '
        self.read_only = False
        self.env = global_env.copy()

    def process_line(self, line):
        """Parse a line and return the text to display for it.

        In read-only mode the Python repr of the parsed expression is returned.
        Otherwise the expression is evaluated and its string form returned.
        """
        print("正在解析...", flush=True)
        expr = read(line)
        if self.read_only:
            return repr(expr)
        value = expr.eval(self.env)
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"name '{expr.string}' is not defined")
            raise NameError(f"undefined value in {expr!r}")
        return str(value)

    @staticmethod
    def format_error(exc):
        """Format an exception as a friendly message."""
        if isinstance(exc, SyntaxError):
            label = "语法错误"
        elif isinstance(exc, NameError):
            label = "名称错误"
        elif isinstance(exc, TypeError):
            label = "类型错误"
        elif isinstance(exc, ZeroDivisionError):
            label = "除零错误"
        elif isinstance(exc, RecursionError):
            label = "递归深度超出限制"
        elif isinstance(exc, OverflowError):
            label = "数值溢出"
        else:
            label = "运行错误"
        return f"{label}: {exc}"

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        if self.read_only:
            print("PyCombinator 只读调试模式：显示表达式的 Python repr。")
        else:
            print("PyCombinator 解释器。输入 exit 或按 Ctrl-D 退出。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ('exit', 'quit'):
                break

            try:
                print(self.process_line(stripped))
            except KeyboardInterrupt:
                print("\n已中断解析")
            except Exception as exc:
                print(self.format_error(exc))
        print("再见！")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        '--read',
        action='store_true',
        help='只读模式：输入表达式后显示其 Python repr',
    )
    args = parser.parse_args(argv)
    repl = REPL()
    repl.read_only = args.read
    repl.run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
