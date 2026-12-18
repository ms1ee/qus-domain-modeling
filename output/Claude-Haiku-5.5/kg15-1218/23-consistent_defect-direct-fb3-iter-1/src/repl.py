"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, find_undefined


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = '> '
        self.env = global_env.copy()
        self.read_only = False

    def evaluate(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as err:
            return f"语法错误：{err}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as err:
            return f"类型错误：{err}"
        except Exception as err:
            return f"运行错误（{type(err).__name__}）：{err}"

        if value is None:
            name = find_undefined(expr, self.env)
            if name is not None:
                return f"错误：未定义的名称 '{name}'"
            return "错误：求值失败"
        return str(value)

    def run(self, read_only=False):
        """Start the interactive loop."""
        self.read_only = read_only
        mode = "读取模式" if read_only else "交互模式"
        print(f"PyCombinator 解释器（{mode}）。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.evaluate(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入的处理。")
                continue
            print(output)
        print("再见！")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [arg for arg in argv if arg != '--read']
    if unknown:
        print(f"无效参数：{' '.join(unknown)}")
        print("用法：python -m src.repl [--read]")
        return 1
    REPL().run(read_only='--read' in argv)
    return 0


if __name__ == '__main__':
    sys.exit(main())
