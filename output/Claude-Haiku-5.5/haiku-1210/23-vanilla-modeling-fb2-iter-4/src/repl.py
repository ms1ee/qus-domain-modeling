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

from src.reader import read
from src.expr import global_env, Number, LambdaFunction, PrimitiveFunction


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.history = []
        self.env = global_env.copy()

    def format_value(self, value):
        if isinstance(value, Number):
            return str(value.value)
        if isinstance(value, (LambdaFunction, PrimitiveFunction)):
            return str(value)
        return repr(value)

    def evaluate_line(self, line):
        """Parse and (unless read-only) evaluate one line; return the output text."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误：{e}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误：{e}"
        except ZeroDivisionError as e:
            return f"运行时错误：除数不能为零（{e}）"
        except Exception as e:  # noqa: BLE001 - report any runtime failure
            return f"运行时错误：{type(e).__name__}: {e}"

        if value is None:
            return "求值错误：表达式中存在未定义的名称，或调用了无效的值"
        return self.format_value(value)

    def run(self):
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器（{mode}）。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            self.history.append(line)
            try:
                output = self.evaluate_line(line)
            except KeyboardInterrupt:
                output = "已中断当前解析/求值"
            print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = '--read' in argv
    REPL(read_only=read_only).run()


if __name__ == '__main__':
    main()
