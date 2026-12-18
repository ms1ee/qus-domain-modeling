"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl           # normal interactive mode
    python -m src.repl --read    # read-only mode: show repr() of parsed expressions
"""

import sys

from src.expr import evaluate, global_env
from src.reader import read


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self):
        self.prompt = "> "
        self.env = global_env.copy()
        self.read_only = False

    def handle(self, line):
        """Process one line of user input and print the result."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate(expr, self.env)
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except (ZeroDivisionError, ValueError, OverflowError) as e:
            print(f"数值错误: {e}")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except Exception as e:
            print(f"运行时错误: {e}")
        else:
            print(value)

    def run(self, read_only=False):
        """Start the interactive loop."""
        try:
            import readline  # noqa: F401  (enables history and line editing if available)
        except ImportError:
            pass

        self.read_only = read_only
        print("欢迎使用 PyCombinator 解释器。输入表达式后按回车执行，Ctrl-D 或 Ctrl-C 退出。")
        if read_only:
            print("当前为只读调试模式：将显示表达式的 Python repr 表示。")

        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not line.strip():
                continue

            try:
                self.handle(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入。")
                continue


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数: {arg}")
            print("用法: python -m src.repl [--read]")
            return 2
    REPL().run(read_only=read_only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
