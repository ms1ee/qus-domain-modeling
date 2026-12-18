"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only debug mode: show repr of parsed expressions
"""
import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.process(line)

    def process(self, line):
        """Parse and (unless read-only) evaluate one line, printing the result."""
        try:
            expr = self._parse_with_status(line)
            if self.read_only:
                print(repr(expr))
                return
            value = expr.eval(self.env)
            if value is None:
                name = expr.find_undefined(self.env)
                raise NameError(f"未定义的名称 '{name}'")
            print(value)
        except KeyboardInterrupt:
            print("\n已中断")
        except SyntaxError as err:
            print(f"语法错误: {err}")
        except NameError as err:
            print(f"名称错误: {err}")
        except TypeError as err:
            print(f"类型错误: {err}")
        except ZeroDivisionError as err:
            print(f"数学错误: {err}")
        except RecursionError:
            print("递归错误: 递归层次过深")
        except Exception as err:
            print(f"运行时错误: {err}")

    def _parse_with_status(self, line):
        status = "解析中..."
        sys.stdout.write(status)
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write("\r" + " " * len(status) + "\r")
            sys.stdout.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument("--read", action="store_true",
                        help="只读调试模式：显示表达式的 repr 表示")
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
