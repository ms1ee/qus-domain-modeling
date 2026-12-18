"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive mode
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables line editing and history for input())
except ImportError:  # pragma: no cover - readline may be unavailable
    readline = None

from src.expr import global_env, evaluate
from src.reader import read

PROMPT = "PyCombinator> "
EXIT_COMMANDS = ("exit", "quit", ":q")
RECURSION_LIMIT = 20000
HISTORY_LENGTH = 1000


def _format_syntax_error(err, source):
    """Format a syntax error in Chinese, with a caret when the location is known."""
    message = err.args[0] if err.args else str(err)
    lines = [f"语法错误: {message}"]
    if err.offset is not None and err.text is not None:
        lines.append(f"  {err.text}")
        lines.append("  " + " " * max(err.offset - 1, 0) + "^")
    return "\n".join(lines)


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = PROMPT
        self.read_only_mode = False
        self.history_enabled = True
        self.global_scope = dict(global_env)

    def _configure_history(self):
        if readline is None:
            return
        try:
            readline.set_history_length(HISTORY_LENGTH if self.history_enabled else 0)
        except Exception:
            pass

    def execute(self, text):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(text)
        except SyntaxError as err:
            print(_format_syntax_error(err, text))
            return

        if self.read_only_mode:
            print(repr(expr))
            return

        try:
            value = evaluate(expr, self.global_scope.copy())
        except RecursionError:
            print("运行时错误: 递归深度超过限制")
        except Exception as err:
            print(f"运行时错误 ({type(err).__name__}): {err}")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        self._configure_history()
        if self.read_only_mode:
            print("PyCombinator 只读调试模式：输入表达式后将显示其 Python repr。")
        else:
            print("欢迎使用 PyCombinator 解释器。输入表达式后回车执行。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")

        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in EXIT_COMMANDS:
                break

            try:
                self.execute(stripped)
            except KeyboardInterrupt:
                print("\n查询已被用户中断。")

        print("再见！")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器交互环境")
    parser.add_argument("--read", action="store_true",
                        help="只读调试模式：显示表达式的 Python repr")
    args = parser.parse_args(argv)

    sys.setrecursionlimit(RECURSION_LIMIT)
    repl = REPL()
    repl.read_only_mode = args.read
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
