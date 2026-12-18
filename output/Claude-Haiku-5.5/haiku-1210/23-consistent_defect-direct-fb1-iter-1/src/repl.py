"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl           # interactive evaluation
    python -m src.repl --read    # read-only mode: show repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import find_undefined, global_env
from src.reader import read


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _banner(self):
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式：输入表达式将显示其 Python repr 表示。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")

    def process(self, line):
        """Parse and (unless read-only) evaluate one line.

        Returns the text to display, or None if there is nothing to display.
        """
        print("解析中...", flush=True)
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误: {e}"
        except ArithmeticError as e:
            return f"运算错误: {e}"
        except RecursionError:
            return "运行错误: 递归深度超出限制"
        except Exception as e:  # noqa: BLE001 - report any runtime failure to the user
            return f"运行错误: {e}"

        if value is None:
            name = find_undefined(expr, self.env)
            if name is not None:
                return f"未定义的名称: '{name}'"
            return "求值失败"
        return str(value)

    def run(self):
        """Start the interactive loop."""
        self._banner()
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break

            if not line.strip():
                continue

            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入。")
                continue

            if output is not None:
                print(output)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
