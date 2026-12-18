"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from .expr import global_env
from .reader import read


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = '> '
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读调试模式：输入表达式将显示其 Python repr 表示。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                if self.read_only:
                    self._read_mode(line)
                else:
                    self._eval_mode(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")

    def _parse(self, line):
        """Parse a line while displaying a parsing status indicator."""
        sys.stdout.write("解析中... (Ctrl+C 可中断)\r")
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write(" " * 32 + "\r")
            sys.stdout.flush()

    def _read_mode(self, line):
        try:
            expr = self._parse(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        print(repr(expr))

    def _eval_mode(self, line):
        try:
            expr = self._parse(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        try:
            value = expr.eval(self.env)
        except Exception as e:
            print(f"执行错误 ({type(e).__name__}): {e}")
            return
        if value is None:
            print("错误: 未定义的名称")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    repl.read_only = '--read' in argv
    repl.run()


if __name__ == '__main__':
    main()
