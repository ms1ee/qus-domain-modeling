"""Interactive read-eval-print loop for PyCombinator.

Run with:
    python -m src.repl          (interactive evaluation)
    python -m src.repl --read   (read-only mode: show Python repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Literal, Name, CallExpr, LambdaExpr

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


def find_undefined_name(expr, env, bound=frozenset()):
    """Return the first name (in evaluation order) that is not defined.

    Returns None if every name referenced by the expression is defined.
    """
    if isinstance(expr, Literal):
        return None
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = find_undefined_name(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = find_undefined_name(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined_name(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.env = global_env.copy()

    def evaluate(self, line):
        """Parse and (unless in read-only mode) evaluate one line.

        Returns the text to display for the result.
        """
        expr = read(line)
        if self.read_only:
            return repr(expr)
        value = expr.eval(self.env)
        if value is None:
            name = find_undefined_name(expr, self.env)
            if name is not None:
                raise NameError(f"未定义的变量 '{name}' (undefined name '{name}')")
            raise NameError("求值失败 (evaluation failed)")
        return str(value)

    def run(self):
        """Start the interactive loop."""
        interactive = sys.stdin.isatty()
        if interactive:
            print(BANNER)
            if self.read_only:
                print("只读模式：显示表达式的 Python 表示 (repr)")
        prompt = self.prompt if interactive else ""
        while True:
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                    print("再见！")
                break
            if not line.strip():
                continue
            try:
                output = self.evaluate(line)
            except KeyboardInterrupt:
                print("\n解析/求值已中断")
                continue
            except SyntaxError as e:
                print(f"语法错误 (输入无效): {e}")
            except NameError as e:
                print(f"名称错误: {e}")
            except TypeError as e:
                print(f"类型错误: {e}")
            except ZeroDivisionError as e:
                print(f"数学错误: {e}")
            except RecursionError:
                print("错误: 递归深度超出限制")
            except Exception as e:
                print(f"错误: {e}")
            else:
                print(output)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    repl = REPL()
    repl.read_only = "--read" in argv
    if repl.read_only:
        repl.prompt = "read> "
    repl.run()


if __name__ == "__main__":
    main()
