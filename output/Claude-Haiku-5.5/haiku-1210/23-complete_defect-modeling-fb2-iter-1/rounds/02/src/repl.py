"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only mode, shows the repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read, INCOMPLETE
from src.expr import global_env


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.history_enabled = True

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D is pressed."""
        self._print_banner()
        while True:
            try:
                expr = self._read_complete_expression()
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！ (Goodbye!)")
                break
            if expr is None:
                continue
            self._evaluate_or_show(expr)

    def _print_banner(self):
        print("PyCombinator 解释器 (PyCombinator Interpreter)")
        if self.read_only:
            print("只读调试模式：输入表达式将显示其 Python 表示 (repr)。")
        else:
            print("输入 Lambda 表达式或函数调用进行求值。")
        print("按 Ctrl-C 或 Ctrl-D 退出。 (Press Ctrl-C or Ctrl-D to exit.)")

    def _read_complete_expression(self):
        """Read input lines until a complete expression is available.

        Returns the parsed Expr, or None if the input was empty or invalid.
        Raises EOFError or KeyboardInterrupt when the user wants to exit.
        """
        lines = []
        while True:
            prompt = self.continuation_prompt if lines else self.prompt
            line = input(prompt)
            if not lines and not line.strip():
                return None
            lines.append(line)
            source = "\n".join(lines)
            try:
                return read(source)
            except SyntaxError as error:
                if str(error) == INCOMPLETE:
                    continue
                print(f"语法错误 (SyntaxError): {error}")
                return None

    def _evaluate_or_show(self, expr):
        """Show the repr in read-only mode, otherwise evaluate and print the result."""
        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except RecursionError:
            print("运行时错误 (RecursionError): 递归深度超出限制 (maximum recursion depth exceeded)")
            return
        except TypeError as error:
            print(f"类型错误 (TypeError): {error}")
            return
        except ZeroDivisionError as error:
            print(f"运行时错误 (ZeroDivisionError): 除数为零 ({error})")
            return
        except Exception as error:
            print(f"运行时错误 ({type(error).__name__}): {error}")
            return

        if value is None:
            print("名称错误 (NameError): 表达式中存在未定义的变量或函数 (undefined name)")
            return
        print(f"结果 (Result): {value}")


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
