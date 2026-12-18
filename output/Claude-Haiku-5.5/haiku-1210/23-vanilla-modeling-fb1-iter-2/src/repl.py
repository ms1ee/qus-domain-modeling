"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show Python repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
    _HAS_READLINE = True
except ImportError:
    _HAS_READLINE = False

from src.reader import read
from src.expr import global_env

USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """Read-eval-print loop."""

    def __init__(self, read_only=False, history_enabled=True, prompt="> "):
        self.prompt = prompt
        self.read_only = read_only
        self.history_enabled = history_enabled
        self.env = global_env.copy()

    def process_line(self, line):
        """Parse and (unless read-only) evaluate one line; return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as err:
            return f"语法错误: {err}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except RecursionError:
            return "运行时错误: 递归深度超过限制"
        except TypeError as err:
            return f"类型错误: {err}"
        except ZeroDivisionError as err:
            return f"数学错误: {err}"
        except (ValueError, OverflowError) as err:
            return f"数值错误: {err}"
        except Exception as err:
            return f"运行时错误: {err}"

        if value is None:
            return "错误: 表达式中存在未定义的变量或函数名"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        if self.history_enabled and _HAS_READLINE:
            readline.set_history_length(1000)

        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读模式: 显示解析后表达式的 Python 表示")

        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break

            if not line.strip():
                continue

            try:
                print(self.process_line(line))
            except KeyboardInterrupt:
                print("\n已中断当前操作")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    read_only = False
    for arg in argv:
        if arg == '--read':
            read_only = True
        else:
            print(USAGE)
            return 2

    sys.setrecursionlimit(10000)
    REPL(read_only=read_only).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
