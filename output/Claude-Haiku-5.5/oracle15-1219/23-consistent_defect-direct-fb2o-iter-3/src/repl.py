"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl           # interactive evaluation
    python -m src.repl --read    # read-only mode: show repr() of parsed expressions
"""

import argparse
import sys

from src.expr import global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_mode: bool = False):
        self.prompt = '> '
        self.read_mode = read_mode
        self.env = global_env.copy()

    def start(self):
        """Run the interactive loop until Ctrl-D or Ctrl-C is pressed at the prompt."""
        mode = "（只读模式）" if self.read_mode else ""
        print(f"PyCombinator 解释器{mode}，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.run_line(line)
        print("再见！")

    def _show_status(self, text: str):
        sys.stdout.write(text)
        sys.stdout.flush()

    def _clear_status(self, text: str):
        sys.stdout.write('\r' + ' ' * len(text) + '\r')
        sys.stdout.flush()

    def run_line(self, line: str):
        """Parse and (unless in read mode) evaluate one line, printing the result."""
        status = "解析中..."
        try:
            self._show_status(status)
            expr = read(line)
            self._clear_status(status)

            if self.read_mode:
                print(repr(expr))
                return

            value = expr.eval(self.env)
            if value is None:
                print("错误：表达式求值失败，可能存在未定义的变量或无效的调用。")
            else:
                print(value)
        except SyntaxError as e:
            print(f"语法错误：{e}")
        except TypeError as e:
            print(f"类型错误：{e}")
        except KeyboardInterrupt:
            print("\n已中断。")
        except Exception as e:
            print(f"运行错误：{type(e).__name__}: {e}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        '--read', action='store_true',
        help='只读模式：解析表达式并显示其 repr() 表示，不执行')
    args = parser.parse_args(argv)
    REPL(read_mode=args.read).start()
    return 0


if __name__ == '__main__':
    sys.exit(main())
