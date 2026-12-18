"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show the repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read


WELCOME_MESSAGE = (
    "PyCombinator 解释器\n"
    "输入表达式并按回车执行。按 Ctrl-C 或 Ctrl-D 退出。"
)

READ_MODE_MESSAGE = "（只读模式：仅显示输入表达式的 Python 表示，不执行）"


def _format_error(kind: str, message: str) -> str:
    """Format an error message in a single, consistent style."""
    return f"错误 [{kind}]: {message}"


def _is_incomplete(source: str) -> bool:
    """Return True if the source is a prefix of a valid expression."""
    try:
        read(source)
        return False
    except SyntaxError as error:
        return str(error) == "Incomplete expression"


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only: bool = False) -> None:
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...            "
        self.read_only = read_only
        self.env = global_env.copy()
        self._input_closed = False

    def run(self) -> None:
        """Start the interactive loop until Ctrl-C or Ctrl-D is pressed."""
        print(WELCOME_MESSAGE)
        if self.read_only:
            print(READ_MODE_MESSAGE)
        while True:
            try:
                source = self._read_source()
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if source is not None:
                self._process(source)
            if self._input_closed:
                print("再见！")
                break

    def _read_source(self):
        """Read lines until a complete expression is entered.

        Returns None for blank input. If input ends while an expression is
        still open, the pending source is returned so its error is displayed,
        and the loop is marked to terminate afterwards.
        """
        lines = []
        while True:
            prompt = self.continuation_prompt if lines else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                if lines:
                    self._input_closed = True
                    return "\n".join(lines)
                raise
            if not lines and not line.strip():
                return None
            lines.append(line)
            source = "\n".join(lines)
            if not _is_incomplete(source):
                return source

    def _process(self, source: str) -> None:
        """Parse, then (unless in read-only mode) evaluate and display the result."""
        try:
            expr = read(source)
        except SyntaxError as error:
            print(_format_error("SyntaxError", str(error)))
            return
        except KeyboardInterrupt:
            print("\n解析已中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
            if value is None:
                name = expr.string if isinstance(expr, Name) else ""
                print(_format_error("NameError", f"未定义的名称 '{name}'"))
                return
            print(value)
        except KeyboardInterrupt:
            print("\n执行已中断")
        except RecursionError:
            print(_format_error("RecursionError", "递归深度超出限制"))
        except NameError as error:
            print(_format_error("NameError", str(error)))
        except TypeError as error:
            print(_format_error("TypeError", str(error)))
        except ZeroDivisionError as error:
            print(_format_error("ZeroDivisionError", str(error)))
        except Exception as error:
            print(_format_error(type(error).__name__, str(error)))


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数: {arg}\n用法: python -m src.repl [--read]")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
