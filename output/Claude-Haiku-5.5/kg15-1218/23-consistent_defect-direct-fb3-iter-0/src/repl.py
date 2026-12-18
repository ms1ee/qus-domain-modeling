"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive environment
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_mode=False):
        self.prompt = "> "
        self.read_mode = read_mode
        self.env = global_env.copy()

    def _parse(self, line):
        """Parse a line, displaying a parsing status indicator meanwhile."""
        sys.stdout.write("解析中...")
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write("\r" + " " * 10 + "\r")
            sys.stdout.flush()

    def execute(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = self._parse(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return

        if self.read_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n计算已被用户中断")
            return
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误：{e}")
            return
        except RecursionError:
            print("运行时错误：递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误：{e}")
            return

        if value is None:
            print("求值失败：表达式中存在未定义的名称或无效的调用")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        mode = "只读调试模式" if self.read_mode else "交互模式"
        print(f"欢迎使用 PyCombinator 解释器（{mode}）")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.execute(line)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_mode = False
    for arg in args:
        if arg == "--read":
            read_mode = True
        else:
            print(f"未知参数：{arg}")
            print("用法：python -m src.repl [--read]")
            return 1
    REPL(read_mode=read_mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
