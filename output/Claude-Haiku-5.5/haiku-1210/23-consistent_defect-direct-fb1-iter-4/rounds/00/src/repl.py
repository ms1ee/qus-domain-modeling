"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # interactive evaluation
    python -m src.repl --read     # read-only: show repr of parsed expressions
    python -m src.repl --debug    # evaluate, also showing repr of expressions
"""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, evaluate

WELCOME = "PyCombinator 解释器。输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。"


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = '> '
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()

    def parse(self, line):
        """Parse a line while displaying a parsing status indicator."""
        status = "解析中..."
        sys.stderr.write(status)
        sys.stderr.flush()
        try:
            return read(line)
        finally:
            sys.stderr.write("\r" + " " * (len(status) * 2 + 2) + "\r")
            sys.stderr.flush()

    def handle_line(self, line):
        """Parse, optionally display, and evaluate one line of input."""
        try:
            expr = self.parse(line)
        except SyntaxError as err:
            print(f"语法错误: {err}")
            return
        except KeyboardInterrupt:
            print("\n解析已中断")
            return

        if self.read_only or self.debug:
            print(repr(expr))
        if self.read_only:
            return

        try:
            value = evaluate(expr, self.env)
            print(value)
        except KeyboardInterrupt:
            print("\n计算已中断")
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
        except NameError as err:
            print(f"名称错误: {err}")
        except TypeError as err:
            print(f"类型错误: {err}")
        except Exception as err:
            print(f"运行时错误: {type(err).__name__}: {err}")

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C exits."""
        print(WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument('--read', action='store_true',
                        help="只读模式：显示输入表达式的 repr 形式，不执行")
    parser.add_argument('--debug', action='store_true',
                        help="调试模式：显示表达式的 repr 形式后再执行")
    args = parser.parse_args(argv)
    REPL(read_only=args.read, debug=args.debug).run()
    return 0


if __name__ == '__main__':
    sys.setrecursionlimit(10000)
    sys.exit(main())
