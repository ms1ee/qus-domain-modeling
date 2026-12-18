"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # normal interactive mode
    python -m src.repl --read   # read-only debug mode: shows repr of parsed AST
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env, undefined_error
from src.reader import read

BANNER = "PyCombinator 解释器 (输入 Ctrl-D 或 Ctrl-C 退出)"
READ_BANNER = "PyCombinator 解释器 - 只读调试模式 (显示表达式的 Python repr，Ctrl-D 或 Ctrl-C 退出)"
USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """Interactive environment for PyCombinator expressions."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...            "
        self.read_only = False
        self.env = global_env.copy()

    def execute(self, expr):
        """Evaluate expr (or show its repr in read-only mode) and print the result."""
        if self.read_only:
            print(repr(expr))
            return
        value = expr.eval(self.env)
        if value is None:
            raise undefined_error(expr)
        print(value)

    def _report_error(self, error):
        if isinstance(error, NameError):
            print(f"名称错误: {error}")
        elif isinstance(error, TypeError):
            print(f"类型错误: {error}")
        elif isinstance(error, RecursionError):
            print("递归错误: 递归深度超出限制")
        elif isinstance(error, ZeroDivisionError):
            print(f"数学错误: {error}")
        elif isinstance(error, (ValueError, OverflowError, ArithmeticError)):
            print(f"数值错误: {error}")
        else:
            print(f"运行错误 ({type(error).__name__}): {error}")

    def run(self):
        """Run the interactive loop until the user exits."""
        print(READ_BANNER if self.read_only else BANNER)
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = []
                    continue
                print("再见！")
                return
            except EOFError:
                print()
                print("再见！")
                return

            if not pending and not line.strip():
                continue
            pending.append(line)
            source = "\n".join(pending)

            try:
                expr = read(source)
            except KeyboardInterrupt:
                print("\n已中断解析")
                pending = []
                continue
            except SyntaxError as error:
                if str(error) == "Incomplete expression":
                    continue
                print(f"语法错误: {error}")
                pending = []
                continue

            pending = []
            try:
                self.execute(expr)
            except KeyboardInterrupt:
                print("\n已中断")
            except Exception as error:
                self._report_error(error)


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    for arg in args:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"未知参数: {arg}")
            print(USAGE)
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
