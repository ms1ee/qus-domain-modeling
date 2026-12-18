"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive environment
    python -m src.repl --read   read-only debug mode (shows Python repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.buffer import Buffer
from src.reader import tokenize, parse_expr
from src.expr import global_env

BANNER = (
    "PyCombinator 解释器\n"
    "输入表达式并按回车执行，Ctrl-C 或 Ctrl-D 退出。"
)


class REPL:
    """Prompt-based interactive environment."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.prompt = "PyCombinator[read]> " if read_only else "PyCombinator> "
        self.env = global_env.copy()

    def start(self):
        """Run the interactive loop until the user exits."""
        print(BANNER)
        if self.read_only:
            print("（只读调试模式：仅显示表达式的 Python repr）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            self.handle_line(line)

    def parse(self, line):
        """Tokenize and parse a single expression from line."""
        buf = Buffer(tokenize(line))
        expr = parse_expr(buf)
        if buf.has_more():
            raise SyntaxError(f"Unexpected extra input starting at '{buf.current()}'")
        return expr

    def handle_line(self, line):
        """Process one line of user input and print the outcome."""
        if not line.strip():
            return

        try:
            expr = self.parse(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except (ZeroDivisionError, ValueError, OverflowError) as e:
            print(f"运行时错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            print("错误: 表达式中包含未定义的名称")
        else:
            print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [a for a in argv if a != "--read"]
    if unknown:
        print("用法: python -m src.repl [--read]")
        return 1
    read_only = "--read" in argv
    REPL(read_only=read_only).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
