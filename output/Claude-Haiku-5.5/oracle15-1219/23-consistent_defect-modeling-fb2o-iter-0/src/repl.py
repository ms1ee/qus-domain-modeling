"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Number

try:
    import readline  # noqa: F401  (enables history and line editing)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


def format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Number):
        return str(value.value)
    return str(value)


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = _HISTORY_AVAILABLE

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        print(BANNER)
        if self.read_only:
            print("只读模式: 将显示表达式的 Python repr 表示")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)
        print("再见!")

    def handle_line(self, line):
        """Parse, and unless in read-only mode evaluate, one line of input."""
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except Exception as error:
            print(f"运行时错误 ({type(error).__name__}): {error}")
            return

        if value is None:
            print("求值失败: 表达式中存在未定义的名称")
        else:
            print(format_value(value))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = "--read" in args
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
