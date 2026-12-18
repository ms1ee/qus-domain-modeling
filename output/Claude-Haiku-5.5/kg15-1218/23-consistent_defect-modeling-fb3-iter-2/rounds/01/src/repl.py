"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read

BANNER = "PyCombinator 解释器。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。"
USAGE = "用法: python -m src.repl [--read]\n  --read  只读调试模式：显示表达式的 Python repr 表示"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history = []
        self.parsing_status = "idle"

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the output."""
        self.parsing_status = "parsing"
        try:
            expr = read(line)
        except SyntaxError as e:
            self.parsing_status = "idle"
            print(f"语法错误：{e}")
            return
        self.parsing_status = "idle"

        if self.read_only:
            print(repr(expr))
            return

        try:
            result = expr.eval(dict(global_env))
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except ZeroDivisionError:
            print("数学错误：除数不能为零")
            return
        except RecursionError:
            print("运行错误：递归深度超出限制")
            return
        except OverflowError as e:
            print(f"数值错误：{e}")
            return
        except Exception as e:
            print(f"运行错误：{e}")
            return

        if result is None:
            print("求值错误：表达式中包含未定义的名称")
        else:
            print(str(result))

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        print(BANNER)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            self.history.append(stripped)
            try:
                self.process(stripped)
            except KeyboardInterrupt:
                self.parsing_status = "idle"
                print("\n已中断当前操作")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数：{arg}")
            print(USAGE)
            return 1
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
