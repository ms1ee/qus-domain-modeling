"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, evaluate_checked

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    readline = None


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = readline is not None
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        sys.setrecursionlimit(5000)
        self._print_banner()
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.execute(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作。")
            except Exception as error:  # report every failure and keep going
                self.report_error(error)

    def execute(self, line):
        """Parse one line; in read-only mode show its repr, otherwise evaluate it."""
        expr = read(line)
        if self.read_only:
            print(repr(expr))
            return
        value = evaluate_checked(expr, self.env)
        print(self.format_value(value))

    def format_value(self, value):
        return str(value)

    def report_error(self, error):
        if isinstance(error, SyntaxError):
            location = ""
            if error.lineno and error.offset:
                location = "（第%d行，第%d列）" % (error.lineno, error.offset)
            print("语法错误%s: %s" % (location, error))
        elif isinstance(error, RecursionError):
            print("递归错误: 递归深度超出限制")
        elif isinstance(error, NameError):
            print("未定义错误: %s" % error)
        elif isinstance(error, TypeError):
            print("类型错误: %s" % error)
        elif isinstance(error, ZeroDivisionError):
            print("除零错误: %s" % error)
        elif isinstance(error, OverflowError):
            print("数值溢出: %s" % error)
        elif isinstance(error, ValueError):
            print("数值错误: %s" % error)
        else:
            print("运行时错误: %s: %s" % (type(error).__name__, error))

    def _print_banner(self):
        print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        if self.read_only:
            print("当前为只读调试模式：将显示表达式的 Python 表示。")
        if not self.history_enabled:
            print("提示：当前环境不支持命令行编辑与历史记录。")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    for arg in args:
        if arg != "--read":
            print("无效的命令行参数: %s" % arg)
            print("用法: python -m src.repl [--read]")
            return 2
    REPL(read_only="--read" in args).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
