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

from src.expr import global_env
from src.reader import read


WELCOME_MESSAGE = (
    "PyCombinator 解释器\n"
    "输入表达式并按回车执行。按 Ctrl-C 或 Ctrl-D 退出。"
)

READ_MODE_MESSAGE = "（只读模式：仅显示输入表达式的 Python 表示，不执行）"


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
            if source is None:
                continue
            self._process(source)

    def _read_source(self):
        """Read lines until a complete expression is entered. Returns None for blank input."""
        lines = []
        while True:
            prompt = self.continuation_prompt if lines else self.prompt
            line = input(prompt)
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
            print(f"语法错误: {error}")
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
                raise NameError("未定义的名称")
            print(value)
        except KeyboardInterrupt:
            print("\n执行已中断")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except NameError as error:
            print(f"运行错误（未定义的名称）: {error}")
        except TypeError as error:
            print(f"类型错误: {error}")
        except Exception as error:
            print(f"运行错误: {error}")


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
