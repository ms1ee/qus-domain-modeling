"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:
    pass

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read


def _find_undefined(expr, env, bound=frozenset()):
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
        return _find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        if self.read_only:
            print("PyCombinator 只读调试模式 (输入表达式查看其 repr，Ctrl-D 或 Ctrl-C 退出)")
        else:
            print("PyCombinator 解释器 (Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.handle(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")

    def handle(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {type(e).__name__}: {e}")
            return
        if value is None:
            name = _find_undefined(expr, self.env)
            if name is not None:
                print(f"运行时错误: 未定义的变量 '{name}'")
            else:
                print("运行时错误: 表达式求值失败")
            return
        print(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = "--read" in args
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
