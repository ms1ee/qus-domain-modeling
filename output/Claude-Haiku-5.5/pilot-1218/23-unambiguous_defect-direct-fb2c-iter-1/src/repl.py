"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "read> " if read_only else "PyCombinator> "
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读调试模式: 将显示输入表达式的 Python repr 表示")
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
            self.process(line)
        print("再见!")

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as err:
            print(f"语法错误: {err}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except TypeError as err:
            print(f"类型错误: {err}")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except ZeroDivisionError:
            print("运行错误: 除数不能为零")
            return
        except (ArithmeticError, ValueError) as err:
            print(f"运行错误: {err}")
            return

        if value is None:
            print("求值错误: 表达式中包含未定义的名称")
        else:
            print(value)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效参数: {arg}。用法: python -m src.repl [--read]")
            return 2
    sys.setrecursionlimit(10000)
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
