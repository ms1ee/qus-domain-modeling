"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import (
    global_env,
    get_last_error,
    reset_error,
    Number,
    LambdaFunction,
    PrimitiveFunction,
)


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C exits."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.execute(line)
        print("再见！")

    def execute(self, line):
        """Parse, evaluate (or only represent) one line of input and print the result."""
        print("正在解析...")
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n解析已中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            reset_error()
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已中断")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except Exception as e:
            print(f"运行错误: {type(e).__name__}: {e}")
            return

        if value is None:
            reason = get_last_error() or "未知原因"
            print(f"求值失败: {reason}")
            return
        print(self.format_value(value))

    @staticmethod
    def format_value(value):
        """Format a value for display."""
        if isinstance(value, Number):
            return str(value)
        if isinstance(value, LambdaFunction):
            return str(value)
        if isinstance(value, PrimitiveFunction):
            return str(value)
        return repr(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    try:
        import readline  # noqa: F401  (enables history and line editing if available)
    except ImportError:
        pass
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
