"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from .expr import CallExpr, LambdaExpr, Literal, Name, global_env
from .reader import read


def find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither in env nor a lambda parameter."""
    if isinstance(expr, Name):
        if expr.string not in env and expr.string not in bound:
            return expr.string
        return None
    if isinstance(expr, Literal):
        return None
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
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits the program."""
        mode = "（只读调试模式 / read-only mode）" if self.read_only else ""
        print(f"PyCombinator 解释器 / interpreter {mode}")
        print("按 Ctrl-C 或 Ctrl-D 退出 / press Ctrl-C or Ctrl-D to exit")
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
                print("\n已中断 / Interrupted")
        print("再见 / Bye")

    def handle(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误 / Syntax error: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            result = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误 / Type error: {e}")
            return
        except RecursionError:
            print("递归深度超出限制 / Recursion depth exceeded")
            return
        except Exception as e:
            print(f"运行时错误 / Runtime error: {type(e).__name__}: {e}")
            return

        if result is None:
            missing = find_undefined(expr, self.env)
            if missing is not None:
                print(f"未定义的名称 / Undefined name: '{missing}'")
            else:
                print("求值失败 / Evaluation failed")
            return
        print(result)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
