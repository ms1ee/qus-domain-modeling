"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # normal interactive mode
    python -m src.repl --read   # read-only mode: print the repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read


class REPL:
    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式：将显示每个表达式的 Python repr 表示。")
        print("输入 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.process(line)

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return
        except KeyboardInterrupt:
            print("\n已中断解析")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断求值")
            return
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except ZeroDivisionError as e:
            print(f"除零错误：{e}")
            return
        except RecursionError:
            print("错误：递归深度超出限制")
            return
        except (ValueError, OverflowError, ArithmeticError) as e:
            print(f"数值错误：{e}")
            return

        if value is None:
            names = expr.undefined_names(self.env)
            if names:
                print(f"错误：未定义的名称：{', '.join(dict.fromkeys(names))}")
            else:
                print("错误：表达式求值失败")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = '--read' in argv
    REPL(read_only=read_only).run()


if __name__ == '__main__':
    main()
