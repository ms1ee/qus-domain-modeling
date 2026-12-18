"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only mode: show the repr of parsed expressions
"""
import sys

from src.reader import read
from src.expr import evaluate, global_env

try:  # Enables line editing and history for input() where available.
    import readline  # noqa: F401
except ImportError:
    pass


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.mode = "normal"
        self.history = []
        self.prompt = "pycomb> "

    def process(self, line):
        """Process one line of input and return the text to display."""
        expr = read(line)
        if self.mode == "read":
            return repr(expr)
        value = evaluate(expr, global_env.copy())
        return str(value)

    def _report_error(self, error):
        if isinstance(error, SyntaxError):
            print(f"语法错误: {error}")
        elif isinstance(error, NameError):
            print(f"未定义的名称错误: {error}")
        elif isinstance(error, TypeError):
            print(f"类型错误: {error}")
        elif isinstance(error, ZeroDivisionError):
            print(f"数学错误: {error}")
        elif isinstance(error, RecursionError):
            print("运行错误: 递归深度超出限制")
        else:
            print(f"运行错误: {error}")

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        print("PyCombinator 解释器 (输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出)")
        if self.mode == "read":
            print("只读调试模式: 显示表达式的 Python repr 表示")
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
            self.history.append(line)

            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print("\n解析已中断")
                continue
            except Exception as error:  # Report any evaluation failure.
                self._report_error(error)
                continue
            print(output)
        print("再见!")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sys.setrecursionlimit(10000)
    repl = REPL()
    if "--read" in argv:
        repl.mode = "read"
        repl.prompt = "read> "
    repl.run()


if __name__ == "__main__":
    main()
