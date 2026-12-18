"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, checked_eval, Procedure


class REPL:
    """Interactive environment.

    read_only: only parse the input and display the Python repr of the expression.
    debug: display the Python repr of the expression before evaluating it.
    """

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()

    def run(self):
        print("欢迎使用 PyCombinator 解释器。按 Ctrl-D 或 Ctrl-C 退出。")
        if self.read_only:
            print("只读模式：仅显示表达式的 Python 表示。")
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
            self.process(line)
        print("再见！")

    def process(self, line):
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("解析已被用户中断。")
            return
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return

        if self.read_only or self.debug:
            print(repr(expr))
        if self.read_only:
            return

        try:
            value = checked_eval(expr, self.env)
            print(self.format_value(value))
        except KeyboardInterrupt:
            print("执行已被用户中断。")
        except NameError as error:
            print(f"名称错误: {error}")
        except TypeError as error:
            print(f"类型错误: {error}")
        except ZeroDivisionError as error:
            print(f"数学错误: {error}")
        except RecursionError:
            print("递归错误: 递归深度超出限制。")
        except Exception as error:
            print(f"运行错误: {error}")

    @staticmethod
    def format_value(value):
        if isinstance(value, Procedure):
            return str(value)
        return str(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式环境")
    parser.add_argument("--read", action="store_true",
                        help="只读模式：解析表达式并显示其 Python repr")
    parser.add_argument("--debug", action="store_true",
                        help="调试模式：执行前显示表达式的 Python repr")
    args = parser.parse_args(argv)
    REPL(read_only=args.read, debug=args.debug).run()


if __name__ == "__main__":
    main()
