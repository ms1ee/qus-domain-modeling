"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # interactive evaluation
    python -m src.repl --read     # read-only mode: show repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read_strict
from src.expr import global_env


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        try:
            expr = read_strict(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except NameError as e:
            print(f"名称错误: {e}")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
            return
        except Exception as e:
            print(f"运行错误: {e}")
            return

        if value is None:
            print("名称错误: 未定义的变量")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})，按 Ctrl-D 或 Ctrl-C 退出。")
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
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    sys.setrecursionlimit(10000)
    repl = REPL()
    repl.read_only = "--read" in argv
    repl.run()


if __name__ == "__main__":
    main()
