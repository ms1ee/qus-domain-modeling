"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import Number, Procedure, global_env

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass


class REPL:
    """The PyCombinator interactive environment.

    With read_only=True the REPL only parses expressions and prints their
    Python representation (debug mode), without evaluating them.
    """

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        print("欢迎使用 PyCombinator 解释器。按 Ctrl-D 或 Ctrl-C 退出。")
        if self.read_only:
            print("已进入只读调试模式：仅显示表达式的 Python repr。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            if not line.strip():
                continue
            self.execute(line)
        print("再见！")

    def execute(self, line):
        """Parse and (unless read-only) evaluate one line of input.

        Returns the evaluated value, or None if nothing was evaluated
        or an error occurred.
        """
        try:
            expr = read(line)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return None

        if self.read_only:
            print(repr(expr))
            return None

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断")
            return None
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return None
        except Exception as error:
            print(f"运行时错误 ({type(error).__name__}): {error}")
            return None

        if value is None:
            print("错误: 未定义的名称")
            return None
        if isinstance(value, (Number, Procedure)):
            print(value)
        else:
            print(repr(value))
        return value


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    read_only = '--read' in argv
    unknown = [arg for arg in argv if arg != '--read']
    if unknown:
        print(f"未知参数: {' '.join(unknown)}", file=sys.stderr)
        print("用法: python -m src.repl [--read]", file=sys.stderr)
        return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
