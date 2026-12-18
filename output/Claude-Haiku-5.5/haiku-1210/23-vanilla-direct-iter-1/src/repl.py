"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import (
    global_env,
    Name,
    CallExpr,
    LambdaExpr,
)


def _find_undefined(expr, env, bound):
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
        return _find_undefined(expr.body, env, bound | set(expr.parameters))
    return None


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only

    def format_value(self, value) -> str:
        return str(value)

    def evaluate_line(self, line: str):
        """Parse and (unless read-only) evaluate one line, printing the outcome."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        env = global_env.copy()
        value = None
        try:
            value = expr.eval(env)
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except RecursionError:
            print("运行错误：递归深度超出限制")
            return
        except Exception as e:
            print(f"运行错误：{type(e).__name__}: {e}")
            return

        if value is None:
            name = _find_undefined(expr, env, frozenset())
            if name is not None:
                print(f"未定义的变量：'{name}'")
            else:
                print("求值失败：表达式无法计算")
            return

        print(self.format_value(value))

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        if self.read_only:
            print("只读模式：仅显示表达式的 Python 表示")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.evaluate_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")
        print("再见！")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    read_only = '--read' in argv
    unknown = [a for a in argv if a != '--read']
    if unknown:
        print(f"无效的参数：{' '.join(unknown)}")
        print("用法：python -m src.repl [--read]")
        return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
