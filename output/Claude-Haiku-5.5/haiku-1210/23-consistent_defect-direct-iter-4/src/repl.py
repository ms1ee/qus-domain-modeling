"""Interactive read-eval-print loop for PyCombinator."""
import sys

from src.reader import read
from src.expr import global_env

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    pass


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only

    def process(self, line):
        """Parse (and, unless read-only, evaluate) a single line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except RecursionError:
            print("运行错误：递归深度超出限制")
            return
        except Exception as e:
            print(f"运行错误：{type(e).__name__}: {e}")
            return

        if value is None:
            print("求值失败：表达式中存在未定义的变量")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        mode = "只读调试模式" if self.read_only else "求值模式"
        print(f"PyCombinator 解释器（{mode}），按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数：{arg}")
            print("用法：python -m src.repl [--read]")
            return 2
    sys.setrecursionlimit(10000)
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
