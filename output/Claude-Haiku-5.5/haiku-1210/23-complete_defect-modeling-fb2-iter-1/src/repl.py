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


def _format_syntax_error(error, source):
    """Format a SyntaxError with its location: the source line and a caret."""
    lines = [f"语法错误: {error}"]
    offset = getattr(error, "offset", None)
    if offset:
        lines.append(f"  {source}")
        lines.append("  " + " " * (offset - 1) + "^")
        lines.append(f"  位置: 第 {getattr(error, 'lineno', 1)} 行, 第 {offset} 列")
    return "\n".join(lines)


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.history_enabled = True

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D is pressed."""
        while True:
            try:
                expr = self._read_complete_expression()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if expr is None:
                continue
            self._evaluate_or_show(expr)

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
                print(_format_syntax_error(error, source))
                return None

    def _evaluate_or_show(self, expr):
        """Show the repr in read-only mode, otherwise evaluate and print the result."""
        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except ZeroDivisionError as error:
            print(f"运行时错误: 除数为零 ({error})")
            return
        except Exception as error:
            print(f"运行时错误: {error}")
            return

        if value is None:
            print("名称错误: 表达式中存在未定义的变量或函数")
            return
        print(value)


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
