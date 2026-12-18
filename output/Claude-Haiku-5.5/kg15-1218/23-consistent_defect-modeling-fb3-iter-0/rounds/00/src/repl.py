"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import LambdaFunction, Number, PrimitiveFunction, global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables line editing and history)
    _READLINE_AVAILABLE = True
except ImportError:
    _READLINE_AVAILABLE = False


def format_value(value):
    """Return a user-friendly string for a runtime value."""
    if isinstance(value, Number):
        return str(value)
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return str(value)
    return repr(value)


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = _READLINE_AVAILABLE
        self.env = global_env.copy()

    def process_line(self, line):
        """Process one line of input and return the text to display."""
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
        except ZeroDivisionError:
            return "运行时错误: 除数不能为零"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except Exception as e:  # pragma: no cover - defensive
            return f"运行时错误: {e}"

        if value is None:
            return "未定义的名称: 表达式中包含未定义的变量"
        return format_value(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读调试模式: 显示表达式的 Python 表示")
        try:
            while True:
                try:
                    line = input(self.prompt)
                except EOFError:
                    print()
                    break
                if not line.strip():
                    continue
                print(self.process_line(line))
        except KeyboardInterrupt:
            print()
        print("再见!")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
