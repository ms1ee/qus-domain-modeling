"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, Number, LambdaProcedure, PrimitiveProcedure, Name

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.env = global_env.copy()

    @staticmethod
    def format_value(value):
        if isinstance(value, Number):
            return str(value)
        if isinstance(value, (LambdaProcedure, PrimitiveProcedure)):
            return str(value)
        return repr(value)

    def process_line(self, line, read_mode=False):
        print("解析中...", file=sys.stderr, flush=True)
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误 (SyntaxError): {e}")
            return

        if read_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env.copy())
            if value is None:
                if isinstance(expr, Name):
                    print(f"名称错误 (NameError): undefined name '{expr.string}'")
                else:
                    print("名称错误 (NameError): undefined name in expression")
                return
            print(self.format_value(value))
        except NameError as e:
            print(f"名称错误 (NameError): {e}")
        except TypeError as e:
            print(f"类型错误 (TypeError): {e}")
        except ZeroDivisionError as e:
            print(f"数学错误 (ZeroDivisionError): {e}")
        except RecursionError:
            print("递归错误 (RecursionError): 递归深度超过限制")
        except Exception as e:
            print(f"运行时错误 ({type(e).__name__}): {e}")

    def run(self, read_mode=False):
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)", file=sys.stderr, flush=True)
        if read_mode:
            print("只读调试模式: 将显示表达式的 Python repr 表示", file=sys.stderr, flush=True)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print(file=sys.stderr)
                print("再见!", file=sys.stderr, flush=True)
                break
            if not line.strip():
                continue
            try:
                self.process_line(line, read_mode)
            except KeyboardInterrupt:
                print("\n已中断当前操作", file=sys.stderr, flush=True)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_mode = "--read" in argv
    REPL().run(read_mode=read_mode)


if __name__ == "__main__":
    main()
