"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Number, LambdaFunction, PrimitiveFunction


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.global_env = global_env
        self.env = global_env.copy()

    @staticmethod
    def format_value(value):
        if isinstance(value, Number):
            return str(value)
        if isinstance(value, LambdaFunction):
            return f"<函数 lambda {', '.join(value.parameters)}>"
        if isinstance(value, PrimitiveFunction):
            return f"<内置函数 {value.name}>"
        return repr(value)

    def process(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误：{e}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return f"类型错误：{e}"
        except ZeroDivisionError as e:
            return f"数学错误：{e}"
        except RecursionError:
            return "运行错误：递归深度超出限制"
        except OverflowError as e:
            return f"数值错误：{e}"
        except Exception as e:
            return f"运行错误：{e}"

        if value is None:
            return "错误：表达式中包含未定义的名称"
        return self.format_value(value)

    def run(self):
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})，按 Ctrl-D 或 Ctrl-C 退出。")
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
                print("\n已中断当前输入的处理")
                continue
            print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = '--read' in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
