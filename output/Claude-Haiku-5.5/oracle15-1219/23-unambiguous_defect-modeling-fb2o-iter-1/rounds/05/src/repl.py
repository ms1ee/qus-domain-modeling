"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only mode: show the repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, LambdaFunction, PrimitiveFunction, Number

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
READ_BANNER = "PyCombinator 解析调试模式 (--read)，输入表达式以显示其 Python 表示 (按 Ctrl-D 或 Ctrl-C 退出)"


class REPL:
    """Prompt-based interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.history_enabled = True
        self.history = []
        self.env = global_env.copy()

    def run(self):
        print(READ_BANNER if self.read_only else BANNER)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            if self.history_enabled:
                self.history.append(line)
            if self.read_only:
                self.show_repr(line)
            else:
                self.evaluate(line)
        print("再见!")

    def show_repr(self, line):
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n已中断")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        print(repr(expr))

    def evaluate(self, line):
        try:
            expr = read(line)
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError:
            print("数学错误: 除数不能为零")
            return
        except OverflowError as e:
            print(f"数值错误: {e}")
            return
        except ValueError as e:
            print(f"数值错误: {e}")
            return
        except RecursionError:
            print("递归深度超出限制")
            return
        if value is None:
            print("求值错误: 表达式中存在未定义的名称或无效的调用")
        else:
            print(self.format_value(value))

    @staticmethod
    def format_value(value):
        if isinstance(value, Number):
            return str(value)
        if isinstance(value, (LambdaFunction, PrimitiveFunction)):
            return str(value)
        return repr(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = "--read" in args
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
