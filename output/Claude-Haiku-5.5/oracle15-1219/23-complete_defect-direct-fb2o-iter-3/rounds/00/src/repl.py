"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "pyc> "
        self.read_only = read_only
        self.env = global_env.copy()

    def process(self, line):
        """Parse and (unless read-only) evaluate one line; return output text."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError:
            return "数学错误: 除数为零"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except NameError as e:
            return f"未定义的名称: {e}"
        except Exception as e:
            return f"运行时错误: {e}"

        if value is None:
            return "错误: 表达式包含未定义的变量"
        return str(value)

    def run(self):
        if self.read_only:
            print("PyCombinator 只读调试模式（仅显示表达式的 repr）")
        else:
            print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print("\n已中断，退出程序")
                break
            print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
