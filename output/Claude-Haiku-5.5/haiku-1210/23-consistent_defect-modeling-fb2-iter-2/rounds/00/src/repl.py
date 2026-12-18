"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
    _HISTORY_ENABLED = True
except ImportError:
    _HISTORY_ENABLED = False

from src.reader import read
from src.expr import global_env


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, read_only: bool = False):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = _HISTORY_ENABLED
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits the program."""
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读调试模式：将显示表达式的 Python 表示形式。")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入。")

    def handle_line(self, line: str):
        """Parse and (unless read-only) evaluate one line, printing the result."""
        print("解析中...")
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except Exception as e:  # runtime errors such as ZeroDivisionError
            print(f"运行时错误: {type(e).__name__}: {e}")
            return
        if value is None:
            print("错误: 未定义的名称或无法求值")
            return
        print(value)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sys.setrecursionlimit(5000)
    repl = REPL(read_only="--read" in argv)
    repl.run()


if __name__ == "__main__":
    main()
