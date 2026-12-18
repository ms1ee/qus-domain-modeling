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

    def __init__(self, read_mode=False):
        self.prompt = "PyCombinator> "
        self.read_mode = read_mode
        self.env = global_env.copy()

    def _status(self, message):
        """Display status information on stderr so stdout only carries results."""
        print(message, file=sys.stderr)

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D."""
        if self.read_mode:
            self._status("只读调试模式：输入表达式后将显示其 Python 表示（repr）。")
        else:
            self._status("欢迎使用 PyCombinator 解释器。按 Ctrl-C 或 Ctrl-D 退出。")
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
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                self._status("已中断当前操作")

    def handle_line(self, line):
        """Parse, and (unless in read mode) evaluate and display one input line."""
        self._status("正在解析...")
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return

        if self.read_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误：{e}")
            return
        except RecursionError:
            print("运行错误：递归深度超出限制")
            return
        except Exception as e:
            print(f"运行错误：{e}")
            return

        if value is None:
            print("错误：表达式中存在未定义的变量")
            return
        print(self.format_value(value))

    @staticmethod
    def format_value(value):
        if isinstance(value, Number):
            return str(value.value)
        if isinstance(value, LambdaFunction):
            return f"<匿名函数 lambda {', '.join(value.parameters)}>"
        if isinstance(value, PrimitiveFunction):
            return f"<内置函数 {value.name}>"
        return str(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_mode = "--read" in argv
    REPL(read_mode=read_mode).run()


if __name__ == "__main__":
    main()
