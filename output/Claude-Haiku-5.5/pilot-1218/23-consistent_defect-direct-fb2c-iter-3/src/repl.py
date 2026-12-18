"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import Name, CallExpr, LambdaExpr, Literal, global_env


def find_undefined(expr, env, bound=frozenset()):
    """Return the name of the first undefined variable in expr, or None."""
    if isinstance(expr, Literal):
        return None
    if isinstance(expr, Name):
        if expr.string not in bound and expr.string not in env:
            return expr.string
        return None
    if isinstance(expr, CallExpr):
        found = find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | set(expr.parameters))
    return None


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读调试模式：将显示表达式的 Python 表示 (repr)")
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

    def process(self, line):
        """Parse, and unless in read-only mode evaluate, one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n已中断解析")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断执行")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("递归错误: 递归深度超出限制")
            return
        except ArithmeticError as e:
            print(f"数学错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            name = find_undefined(expr, self.env)
            if name is not None:
                print(f"名称错误: 未定义的名称 '{name}'")
            else:
                print("求值失败: 表达式无法计算")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == '--read':
            read_only = True
        else:
            print(f"无效参数: '{arg}'。用法: python -m src.repl [--read]")
            return 1
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
