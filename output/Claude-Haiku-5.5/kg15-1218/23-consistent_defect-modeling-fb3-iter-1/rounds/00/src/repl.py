"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env


class REPL:
    """The interactive programming environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.readOnlyMode = read_only
        self.history = []
        self.env = global_env.copy()

    def run(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

        print("PyCombinator 解释器")
        if self.readOnlyMode:
            print("只读调试模式：输入表达式将显示其 Python 表示形式。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")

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
            self.execute(line)

    def execute(self, line):
        """Parse and (unless read-only) evaluate one line, printing the outcome."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return

        if self.readOnlyMode:
            print(repr(expr))
            return

        value = None
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n计算已被用户中断")
            return
        except RecursionError:
            print("运行时错误：超出最大递归深度")
            return
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except ZeroDivisionError:
            print("运行时错误：除数为零")
            return
        except (ValueError, OverflowError) as e:
            print(f"运行时错误：{e}")
            return

        if value is None:
            print("求值失败：表达式中存在未定义的名称")
            return
        print(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效的参数：{arg}")
            print("用法：python -m src.repl [--read]")
            sys.exit(1)
    sys.setrecursionlimit(10000)
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
