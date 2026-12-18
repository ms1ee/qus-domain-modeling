"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env, Name, Literal, CallExpr, LambdaExpr
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first undefined name in expr, or None if all names are defined."""
    if isinstance(expr, Literal):
        return None
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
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
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = '> '
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D, Ctrl-C, or exit."""
        print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            if line.strip() in ('exit', 'quit'):
                break
            self.process(line)
        print("再见！")

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            print("解析中...")
            expr = read(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as e:
            self._report_syntax_error(line, e)
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            undefined = _find_undefined(expr, self.env)
            if undefined is not None:
                print(f"错误：未定义的名称 '{undefined}'")
                return
            result = expr.eval(self.env)
            if result is None:
                print("错误：求值失败")
                return
            print(result)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
        except TypeError as e:
            print(f"类型错误：{e}")
        except ZeroDivisionError as e:
            print(f"算术错误：{e}")
        except Exception as e:
            print(f"运行时错误：{e}")

    @staticmethod
    def _report_syntax_error(line, error):
        print(f"语法错误：{error}")
        offset = getattr(error, 'offset', None)
        if isinstance(offset, int) and offset > 0:
            print(line)
            print(' ' * (offset - 1) + '^')


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    repl = REPL()
    if '--read' in args:
        repl.read_only = True
    repl.run()


if __name__ == '__main__':
    main()
