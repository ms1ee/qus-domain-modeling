"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import evaluate, global_env
from src.reader import read


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Run the interactive loop until Ctrl-D or Ctrl-C is pressed."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.handle_line(line)

    def _parse(self, line):
        """Parse a line while displaying a status message."""
        message = "正在解析..."
        sys.stdout.write(message + "\r")
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write(" " * len(message) + "\r")
            sys.stdout.flush()

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = self._parse(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return
        except KeyboardInterrupt:
            print("\n已中断解析。")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate(expr, self.env)
            print(value)
        except KeyboardInterrupt:
            print("\n已中断执行。")
        except Exception as e:
            print(f"运行错误 [{type(e).__name__}]：{e}")


def main():
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：输入表达式后显示其 Python repr",
    )
    args = parser.parse_args()
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
