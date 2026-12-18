"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

from src.expr import global_env, pop_error
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "> "
        self.read_only = False
        self.env = global_env.copy()

    def _setup_history(self):
        try:
            import readline  # noqa: F401  enables history and line editing
        except ImportError:
            pass

    def _parse(self, line):
        sys.stdout.write("解析中...\r")
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write(" " * 12 + "\r")
            sys.stdout.flush()

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        pop_error()
        try:
            expr = self._parse(line)
            if self.read_only:
                print(repr(expr))
                return
            value = expr.eval(self.env)
            if value is None:
                reason = pop_error() or "表达式求值失败"
                print(f"求值错误: {reason}")
                return
            print(value)
        except KeyboardInterrupt:
            print("\n已中断")
        except SyntaxError as e:
            print(f"语法错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError as e:
            print(f"算术错误: {e}")
        except RecursionError:
            print("递归错误: 递归深度超出限制")
        except Exception as e:
            print(f"运行时错误: {type(e).__name__}: {e}")

    def run(self):
        self._setup_history()
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            self.handle_line(line)
        print("再见")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator REPL")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式的 repr 而不求值",
    )
    args = parser.parse_args(argv)
    repl = REPL()
    repl.read_only = args.read
    repl.run()


if __name__ == "__main__":
    main()
