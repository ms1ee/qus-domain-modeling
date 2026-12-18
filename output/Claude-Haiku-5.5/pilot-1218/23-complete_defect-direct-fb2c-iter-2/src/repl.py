"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # interactive mode
    python -m src.repl --read     # read-only mode: show repr of parsed expressions
    python -m src.repl --debug    # show repr before evaluating
"""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, Name

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


def _format_error(label, err):
    """Format an error line: Chinese label, Python exception name, and message."""
    return f"{label} ({type(err).__name__}): {err}"


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...            "
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Returns an exit status code."""
        print(BANNER)
        if self.read_only:
            print("[只读模式] 仅解析表达式并显示其 repr")
        elif self.debug:
            print("[调试模式] 将显示每个表达式的 repr")
        while True:
            try:
                source = self._read_source()
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                return 0
            if source is None:
                continue
            self.process(source)

    def _read_source(self):
        """Read one complete statement, prompting for continuation lines if needed."""
        lines = []
        while True:
            prompt = self.continuation_prompt if lines else self.prompt
            line = input(prompt)
            if not lines and not line.strip():
                return None
            lines.append(line)
            source = "\n".join(lines)
            if not self._is_incomplete(source):
                return source

    @staticmethod
    def _is_incomplete(source):
        try:
            read(source)
        except SyntaxError as err:
            return str(err) == "Incomplete expression"
        return False

    def process(self, source):
        """Parse, optionally display, and evaluate one input."""
        try:
            expr = read(source)
        except SyntaxError as err:
            self._report_syntax_error(source, err)
            return
        except KeyboardInterrupt:
            print("\n解析已中断")
            return

        if self.read_only or self.debug:
            print(repr(expr))
        if self.read_only:
            return

        try:
            value = expr.eval(self.env)
            if value is None:
                name = expr.string if isinstance(expr, Name) else "?"
                print(_format_error("名称错误", NameError(f"name '{name}' is not defined")))
                return
            print(value)
        except NameError as err:
            print(_format_error("名称错误", err))
        except TypeError as err:
            print(_format_error("类型错误", err))
        except ZeroDivisionError as err:
            print(_format_error("数学错误", err))
        except RecursionError as err:
            print(_format_error("运行时错误", err))
        except KeyboardInterrupt:
            print("\n执行已中断")
        except Exception as err:
            print(_format_error("运行时错误", err))

    @staticmethod
    def _report_syntax_error(source, err):
        print(_format_error("语法错误", err))
        offset = getattr(err, "offset", None)
        if offset and "\n" not in source:
            print(f"  {source}")
            print("  " + " " * (offset - 1) + "^")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式：解析表达式并显示其 repr，不执行",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="调试模式：执行前显示表达式的 repr",
    )
    args = parser.parse_args(argv)
    return REPL(read_only=args.read, debug=args.debug).run()


if __name__ == "__main__":
    sys.exit(main())
