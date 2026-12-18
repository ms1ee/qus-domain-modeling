"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

from src.expr import evaluate, global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, history_enabled=True):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = history_enabled
        self.env = global_env.copy()

    def evaluate_line(self, line):
        """Parse and (unless read-only) evaluate one line, returning the output text."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.read_only:
            return repr(expr)

        try:
            value = evaluate(expr, self.env)
        except NameError as e:
            return f"名称错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError as e:
            return f"数学错误: {e}"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except Exception as e:
            return f"运行时错误: {e}"
        return str(value)

    def _enable_line_editing(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

    def run(self):
        """Start the interactive loop. Ctrl-C and Ctrl-D exit the program."""
        if self.history_enabled:
            self._enable_line_editing()

        mode = "只读模式（显示表达式的 Python repr）" if self.read_only else "求值模式"
        print(f"欢迎使用 PyCombinator 解释器 - {mode}")
        print("按 Ctrl-D 或 Ctrl-C 退出。")

        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not line.strip():
                continue

            try:
                print(self.evaluate_line(line))
            except KeyboardInterrupt:
                print("\n已中断。")
                break

        print("再见！")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器交互环境")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式：输入表达式后显示其 Python repr",
    )
    args = parser.parse_args(argv)

    sys.setrecursionlimit(10000)
    REPL(read_only=args.read).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
