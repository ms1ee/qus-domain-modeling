"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive environment
    python -m src.repl --read   # read-only mode: print the repr of parsed expressions
"""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, find_undefined_name


class REPL:
    """Prompt-based interactive environment."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator[read]> " if read_only else "PyCombinator> "
        self.env = global_env.copy()

    def start(self):
        """Run the interactive loop until the user exits."""
        print("PyCombinator 解释器")
        print("输入表达式后回车执行，输入 exit 或 quit 退出（Ctrl-C / Ctrl-D 也可退出）。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break
            self.process(stripped)
        print("再见！")

    def process(self, line):
        """Read, evaluate (or display the repr of) one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n解析已中断。")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
            if value is None:
                missing = find_undefined_name(expr, self.env)
                if missing is None:
                    print("错误: 未定义的名称")
                else:
                    print(f"错误: 未定义的名称 '{missing}'")
            else:
                print(value)
        except KeyboardInterrupt:
            print("\n执行已中断。")
        except TypeError as e:
            print(f"类型错误: {e}")
        except RecursionError:
            print("递归错误: 递归深度超出限制")
        except (ArithmeticError, ValueError) as e:
            print(f"数值错误: {e}")
        except Exception as e:  # noqa: BLE001
            print(f"运行时错误: {e}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式：解析表达式并显示其 Python repr 表示，不执行",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
