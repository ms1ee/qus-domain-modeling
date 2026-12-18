"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr() of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
READ_BANNER = "PyCombinator 只读调试模式 (输入表达式查看其 repr 表示，按 Ctrl-D 或 Ctrl-C 退出)"


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only: bool = False) -> None:
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self) -> None:
        """Start the interactive loop until the user exits."""
        print(READ_BANNER if self.read_only else BANNER)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见!")
                break
            if not line.strip():
                continue
            self.execute(line)

    def execute(self, line: str) -> None:
        """Parse and (unless in read-only mode) evaluate one line of input."""
        if self.read_only:
            self._show_repr(line)
            return
        expr = self._parse(line)
        if expr is None:
            return
        self._evaluate(expr)

    def _parse(self, line: str):
        print("正在解析...")
        try:
            return read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
        return None

    def _show_repr(self, line: str) -> None:
        expr = self._parse(line)
        if expr is not None:
            print(repr(expr))

    def _evaluate(self, expr) -> None:
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except NameError as e:
            print(f"名称错误: {e}")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("递归深度超出限制")
            return
        except (ArithmeticError, ValueError) as e:
            print(f"数值错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            if isinstance(expr, Name):
                print(f"名称错误: name '{expr.string}' is not defined")
            else:
                print("错误: 表达式没有返回值")
            return
        print(value)


def main(argv=None) -> None:
    """Entry point: parse command-line options and start the REPL."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效的参数: {arg}")
            print("用法: python -m src.repl [--read]")
            sys.exit(1)
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
