"""Interactive read-eval-print loop for PyCombinator.

Run with:
    python -m src.repl           # interactive evaluation
    python -m src.repl --read    # read-only debug mode (shows repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read, INCOMPLETE

USAGE = "用法: python -m src.repl [--read]"

BANNER = (
    "PyCombinator 解释器\n"
    "输入表达式后回车即可执行，Ctrl-D 或 Ctrl-C 退出。\n"
    "使用 --read 参数可进入只读调试模式（显示表达式的 Python repr）。"
)

ERROR_TYPES = (
    (SyntaxError, "语法错误"),
    (NameError, "名称错误"),
    (TypeError, "类型错误"),
    (ZeroDivisionError, "除零错误"),
    (OverflowError, "数值溢出"),
    (ValueError, "数值错误"),
    (RecursionError, "递归深度超出限制"),
)


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_mode=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_mode = read_mode
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C is pressed at the prompt."""
        print(BANNER)
        pending = []
        while True:
            prompt = self.prompt if not pending else self.continuation_prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见!")
                break

            if not pending and not line.strip():
                continue
            pending.append(line)
            source = "\n".join(pending)

            try:
                expr = self.parse(source)
            except SyntaxError as error:
                if str(error) == INCOMPLETE:
                    continue  # wait for more input
                self.report(error, source)
                pending = []
                continue
            except KeyboardInterrupt:
                print("\n已中断解析")
                pending = []
                continue

            pending = []
            try:
                self.execute(expr)
            except KeyboardInterrupt:
                print("\n已中断执行")
            except Exception as error:  # noqa: BLE001 - report every runtime failure
                self.report(error, source)

    def parse(self, source):
        """Parse the source text into an expression tree."""
        if self.read_mode:
            print("正在解析...")
        return read(source)

    def execute(self, expr):
        """Evaluate the expression, or in read mode print its Python representation."""
        if self.read_mode:
            print(repr(expr))
            return
        value = expr.eval(self.env)
        if value is None:
            print("错误: 表达式包含未定义的名称，无法求值")
            return
        print(value)

    def report(self, error, source):
        """Print a formatted error message in Chinese."""
        label = "运行时错误"
        for error_type, name in ERROR_TYPES:
            if isinstance(error, error_type):
                label = name
                break
        print(f"{label}: {error}")
        if isinstance(error, SyntaxError):
            position = getattr(error, "position", None)
            if position is not None:
                print(source)
                print(" " * position + "^")


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    if argv is None:
        argv = sys.argv[1:]
    read_mode = False
    for arg in argv:
        if arg == "--read":
            read_mode = True
        else:
            print(f"无效参数: {arg}")
            print(USAGE)
            return 2
    REPL(read_mode=read_mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
