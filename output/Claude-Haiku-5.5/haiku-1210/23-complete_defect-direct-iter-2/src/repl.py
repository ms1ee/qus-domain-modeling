"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import CallExpr, Expr, LambdaExpr, Name, global_env
from src.reader import read


def find_undefined(expr: Expr, env, bound=frozenset()):
    """Return the first free name in expr that is neither in env nor bound, else None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        missing = find_undefined(expr.operator, env, bound)
        if missing is not None:
            return missing
        for operand in expr.operands:
            missing = find_undefined(operand, env, bound)
            if missing is not None:
                return missing
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.env = global_env.copy()
        self.read_mode = False

    def run(self, read_mode=False):
        self.read_mode = read_mode
        try:
            import readline  # noqa: F401  (enables history and line editing if available)
        except ImportError:
            pass
        sys.setrecursionlimit(10000)

        if read_mode:
            print("PyCombinator 解析调试模式 (输入表达式查看其 repr，Ctrl-D 或 Ctrl-C 退出)")
        else:
            print("PyCombinator 解释器 (输入表达式求值，Ctrl-D 或 Ctrl-C 退出)")

        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.execute(line)

    def execute(self, line):
        """Parse, evaluate (or display repr in read mode) and print the result of one line."""
        try:
            sys.stdout.write("正在解析...")
            sys.stdout.flush()
            expr = read(line)
            sys.stdout.write("\r" + " " * 12 + "\r")
            sys.stdout.flush()
        except SyntaxError as e:
            sys.stdout.write("\r" + " " * 12 + "\r")
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n已中断解析")
            return

        if self.read_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env.copy())
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
            return
        except RecursionError:
            print("递归深度超出限制")
            return
        except KeyboardInterrupt:
            print("\n已中断求值")
            return
        except Exception as e:
            print(f"运行错误: {e}")
            return

        if value is None:
            missing = find_undefined(expr, self.env)
            if missing is not None:
                print(f"未定义的名称: {missing}")
            else:
                print("求值失败")
        else:
            print(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    REPL().run(read_mode="--read" in args)


if __name__ == "__main__":
    main()
