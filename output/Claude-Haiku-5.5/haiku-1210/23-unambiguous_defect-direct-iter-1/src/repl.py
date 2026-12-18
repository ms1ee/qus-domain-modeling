"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:  # Enable history and line editing when available.
    import readline  # noqa: F401
except ImportError:
    pass

from src.reader import read
from src.expr import Name, Value, global_env

BANNER = (
    "PyCombinator 解释器\n"
    "输入表达式并回车执行，例如: add(1, 2)  或  (lambda x: mul(x, x))(5)\n"
    "按 Ctrl-C 或 Ctrl-D 退出。"
)


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until the user exits."""
        print(BANNER)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.handle_line(line)

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        if self.debug:
            print("[解析中...]")
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only or self.debug:
            print(repr(expr))
        if self.read_only:
            return

        try:
            value = expr.eval(self.env)
            if value is None:
                if isinstance(expr, Name):
                    raise NameError(f"未定义的名称 '{expr.string}'")
                raise NameError("表达式没有返回值")
            print(self.format_value(value))
        except KeyboardInterrupt:
            print("\n执行已被用户中断")
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError as e:
            print(f"数学错误: 除数不能为零 ({e})")
        except ValueError as e:
            print(f"数值错误: {e}")
        except RecursionError:
            print("递归错误: 递归深度超出限制")
        except Exception as e:  # Keep the REPL alive on unexpected errors.
            print(f"运行时错误: {type(e).__name__}: {e}")

    @staticmethod
    def format_value(value):
        if isinstance(value, Value):
            return str(value)
        return repr(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式：解析表达式并显示其 Python repr，不执行",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="调试模式：在执行前显示表达式的 Python repr",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read, debug=args.debug).run()


if __name__ == "__main__":
    main()
