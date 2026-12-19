"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, prompt="PC> ", read_only=False):
        self.prompt = prompt
        self.read_only = read_only
        self.env = global_env.copy()

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return
        if value is None:
            print("求值失败")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        # Only show the prompt when a person is typing at a terminal; when input is
        # piped, the prompt would otherwise be mixed into the result output.
        interactive = sys.stdin.isatty()
        prompt = self.prompt if interactive else ""
        while True:
            try:
                line = input(prompt)
            except EOFError:
                if interactive:
                    print()
                break
            except KeyboardInterrupt:
                if interactive:
                    print()
                break
            line = line.strip()
            if not line:
                continue
            if line in ("exit", "quit"):
                break
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式的 Python repr 表示而不求值",
    )
    args = parser.parse_args(argv)
    if sys.stdin.isatty():
        if args.read:
            print("PyCombinator 只读调试模式 (Ctrl-D 或 Ctrl-C 退出)")
        else:
            print("PyCombinator 解释器 (输入 exit 或按 Ctrl-D 退出)")
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
