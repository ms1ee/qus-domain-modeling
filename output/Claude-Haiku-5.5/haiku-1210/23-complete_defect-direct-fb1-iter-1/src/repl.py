"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr


def _find_undefined(expr, env, bound=()):
    """Return the name of the first undefined variable in expr, or None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = _find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = _find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound + tuple(expr.parameters))
    return None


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

    def _read_line(self):
        if sys.stdin.isatty():
            return input(self.prompt)
        line = sys.stdin.readline()
        if line == "":
            raise EOFError
        return line.rstrip("\r\n")

    def run(self):
        interactive = sys.stdin.isatty()
        if interactive:
            print("欢迎使用 PyCombinator 解释器。按 Ctrl-D 或 Ctrl-C 退出。")
            if self.read_only:
                print("只读模式：仅显示表达式的 Python 表示。")
        while True:
            try:
                line = self._read_line()
            except EOFError:
                if interactive:
                    print()
                break
            except KeyboardInterrupt:
                if interactive:
                    print()
                break
            if not line.strip():
                continue
            self.process(line)
        if interactive:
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
            value = expr.eval(self.env)
            if value is None:
                name = _find_undefined(expr, self.env)
                if name is not None:
                    print(f"名称错误: name '{name}' is not defined")
                else:
                    print("名称错误: 存在未定义的名称")
                return
            print(str(value))
        except KeyboardInterrupt:
            print("执行已被用户中断。")
        except TypeError as error:
            print(f"类型错误: {error}")
        except ZeroDivisionError as error:
            print(f"数学错误: {error}")
        except RecursionError:
            print("递归错误: 递归深度超出限制。")
        except Exception as error:
            print(f"运行错误: {error}")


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
