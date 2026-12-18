"""Interactive read-eval-print loop for PyCombinator."""

import re
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env, Name
from src.reader import read

INCOMPLETE_MESSAGE = "Incomplete expression"
_ASSIGN_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)\s*(.*)$", re.DOTALL)


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _print_banner(self):
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式：输入表达式后显示其 Python 表示（repr）。")
        print("输入 name = 表达式 可定义变量或函数。按 Ctrl-D 或 Ctrl-C 退出。")

    def _report(self, exc):
        if isinstance(exc, SyntaxError):
            print(f"语法错误: {exc}")
        elif isinstance(exc, NameError):
            print(f"名称错误: {exc}")
        elif isinstance(exc, TypeError):
            print(f"类型错误: {exc}")
        elif isinstance(exc, ZeroDivisionError):
            print("运行错误: 除数不能为零")
        elif isinstance(exc, RecursionError):
            print("运行错误: 递归深度超出限制")
        elif isinstance(exc, (ValueError, OverflowError, ArithmeticError)):
            print(f"运行错误: {exc}")
        else:
            print(f"未知错误: {exc}")

    def execute(self, source):
        """Parse and (unless in read-only mode) evaluate one complete input."""
        match = _ASSIGN_RE.match(source)
        if match:
            name = match.group(1)
            expr_text = match.group(2)
        else:
            name = None
            expr_text = source

        expr = read(expr_text)

        if self.read_only:
            print(repr(expr))
            return

        value = expr.eval(self.env)
        if value is None:
            if isinstance(expr, Name):
                print(f"未定义的名称: '{expr.string}'")
            else:
                print("求值失败")
            return

        if name is not None:
            self.env[name] = value
            print(f"{name} = {value}")
        else:
            print(value)

    def run(self):
        """Start the interactive loop."""
        self._print_banner()
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = []
                    continue
                break

            if not pending and not line.strip():
                continue

            pending.append(line)
            source = "\n".join(pending)
            try:
                self.execute(source)
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE_MESSAGE:
                    continue
                self._report(exc)
            except KeyboardInterrupt:
                print("\n已中断当前操作")
            except Exception as exc:
                self._report(exc)
            pending = []


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
