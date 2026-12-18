"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read


class REPL:
    """Command-line interactive environment.

    mode 'normal' evaluates expressions and prints results.
    mode 'read' only parses expressions and prints their repr().
    """

    def __init__(self, mode="normal"):
        self.prompt = "> "
        self.mode = mode
        self.history = []

    def process_line(self, line):
        """Parse and (in normal mode) evaluate one line; return output text."""
        expr = read(line)
        if self.mode == "read":
            return repr(expr)
        value = expr.eval(global_env.copy())
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"name '{expr.string}' is not defined")
            raise NameError("expression has no value (undefined name)")
        return str(value)

    def format_error(self, exc):
        if isinstance(exc, SyntaxError):
            return f"语法错误: {exc}"
        if isinstance(exc, NameError):
            return f"名称错误: {exc}"
        if isinstance(exc, TypeError):
            return f"类型错误: {exc}"
        if isinstance(exc, ZeroDivisionError):
            return f"数学错误: {exc}"
        if isinstance(exc, RecursionError):
            return "递归错误: 递归深度超出限制"
        return f"运行时错误: {type(exc).__name__}: {exc}"

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        if self.mode == "read":
            print("PyCombinator 只读调试模式：输入表达式以显示其 Python 表示。")
        else:
            print("PyCombinator 解释器。输入表达式并回车执行，Ctrl-D 或 Ctrl-C 退出。")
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
                output = self.process_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")
                continue
            except Exception as exc:
                print(self.format_error(exc))
                continue
            print(output)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    mode = "normal"
    for arg in argv:
        if arg == "--read":
            mode = "read"
        else:
            print(f"未知参数: {arg}。可用参数: --read")
            return 1
    REPL(mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
