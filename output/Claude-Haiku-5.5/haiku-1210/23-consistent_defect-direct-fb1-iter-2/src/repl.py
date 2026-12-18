"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only mode: show repr() of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr


def _undefined_names(expr, env, bound=frozenset()):
    """Collect names used in expr that are neither in env nor lexically bound."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return []
        return [expr.string]
    if isinstance(expr, CallExpr):
        result = _undefined_names(expr.operator, env, bound)
        for operand in expr.operands:
            result += _undefined_names(operand, env, bound)
        return result
    if isinstance(expr, LambdaExpr):
        return _undefined_names(expr.body, env, bound | set(expr.parameters))
    return []


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "> "
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读模式：输入表达式后将显示其 Python 表示 (repr)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")

    def process(self, line):
        """Parse and (unless read-only) evaluate one line, printing the result."""
        sys.stdout.write("正在解析...\r")
        sys.stdout.flush()
        try:
            expr = read(line)
        except SyntaxError as e:
            sys.stdout.write(" " * 20 + "\r")
            print(f"语法错误: {e}")
            return
        sys.stdout.write(" " * 20 + "\r")
        sys.stdout.flush()

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except Exception as e:  # runtime errors such as division by zero
            print(f"运行时错误: {type(e).__name__}: {e}")
            return

        if value is None:
            names = []
            for name in _undefined_names(expr, self.env):
                if name not in names:
                    names.append(name)
            if names:
                print("未定义的名称: " + ", ".join(names))
            else:
                print("求值失败")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [a for a in argv if a != "--read"]
    if unknown:
        print("用法: python -m src.repl [--read]")
        return 2
    repl = REPL()
    repl.read_only = "--read" in argv
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
