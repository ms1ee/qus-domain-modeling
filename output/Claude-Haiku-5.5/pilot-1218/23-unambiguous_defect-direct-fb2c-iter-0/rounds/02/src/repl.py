"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import evaluate, global_env
from src.reader import read

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
READ_BANNER = "只读调试模式：仅显示表达式的 Python 表示 (repr)"


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        print(BANNER)
        if self.read_only:
            print(READ_BANNER)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            try:
                self.execute(line)
            except KeyboardInterrupt:
                self._clear_status()
                print("\n已中断当前操作")

    def execute(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        try:
            expr = self.parse(line)
        except SyntaxError as exc:
            print(f"语法错误: {exc}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            self._show_status("正在求值...")
            try:
                value = evaluate(expr, self.env)
            finally:
                self._clear_status()
            print(value)
        except NameError as exc:
            print(f"未定义的名称: {exc}")
        except TypeError as exc:
            print(f"类型错误: {exc}")
        except ZeroDivisionError as exc:
            print(f"数学错误: {exc}")
        except RecursionError:
            print("递归深度超出限制")
        except ArithmeticError as exc:
            print(f"数值错误: {exc}")
        except ValueError as exc:
            print(f"数值错误: {exc}")
        except Exception as exc:
            print(f"运行时错误: {exc}")

    def parse(self, line):
        """Parse a line into an expression, displaying parsing status."""
        self._show_status("正在解析...")
        try:
            return read(line)
        finally:
            self._clear_status()

    def _show_status(self, text):
        sys.stdout.write(f"\r{text}")
        sys.stdout.flush()

    def _clear_status(self):
        sys.stdout.write("\r" + " " * 30 + "\r")
        sys.stdout.flush()


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效参数: {arg}  (可用参数: --read)")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
