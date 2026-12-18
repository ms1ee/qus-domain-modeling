"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: print repr of parsed expression
"""

import sys

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:
    pass

from src.expr import evaluate, global_env
from src.reader import INCOMPLETE, read

USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """The interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...            "
        self.read_only = read_only
        self.env = global_env.copy()

    def _read_input(self, prompt):
        return input(prompt)

    def _collect(self, first_line):
        """Read continuation lines until the input forms a complete expression."""
        lines = [first_line]
        while True:
            text = "\n".join(lines)
            try:
                read(text)
                return text
            except SyntaxError as e:
                if str(e) != INCOMPLETE:
                    # A genuine error; process() will report it.
                    return text
            lines.append(self._read_input(self.continuation_prompt))

    def process(self, text):
        """Parse and (unless read-only) evaluate one complete input, printing the result."""
        print("正在解析...")
        try:
            expr = read(text)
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
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except Exception as e:
            print(f"运行错误: {e}")
        else:
            print(str(value))

    def _print_welcome(self):
        print("欢迎使用 PyCombinator 解释器。")
        if self.read_only:
            print("当前为只读调试模式：显示表达式的 Python repr 表示。")
        print("输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")

    def run(self):
        """Start the interactive loop."""
        self._print_welcome()
        while True:
            try:
                line = self._read_input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break

            if not line.strip():
                continue

            try:
                text = self._collect(line)
            except (EOFError, KeyboardInterrupt):
                print()
                print("输入已取消")
                continue

            try:
                self.process(text)
            except KeyboardInterrupt:
                print()
                print("已中断当前操作")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print(USAGE)
        return 2
    repl = REPL(read_only="--read" in argv)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
