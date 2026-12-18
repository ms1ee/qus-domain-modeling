"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read


def _find_undefined(expr, env, bound, found):
    """Collect names referenced by expr that are not defined anywhere."""
    if isinstance(expr, Name):
        name = expr.string
        if name not in bound and name not in env and name not in found:
            found.append(name)
    elif isinstance(expr, CallExpr):
        _find_undefined(expr.operator, env, bound, found)
        for operand in expr.operands:
            _find_undefined(operand, env, bound, found)
    elif isinstance(expr, LambdaExpr):
        _find_undefined(expr.body, env, bound | set(expr.parameters), found)
    return found


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

    def process(self, line):
        """Parse (and, outside read-only mode, evaluate) one line.

        Returns the text to display. Raises SyntaxError, TypeError or other
        exceptions on failure.
        """
        expr = read(line)
        if self.read_only:
            return repr(expr)
        value = expr.eval(self.env.copy())
        if value is None:
            undefined = _find_undefined(expr, self.env, set(), [])
            if undefined:
                return "错误: 未定义的名称 " + ", ".join(undefined)
            return "错误: 表达式求值失败"
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C and Ctrl-D exit."""
        if self.read_only:
            print("PyCombinator 调试模式（只解析并显示 repr，按 Ctrl-D 或 Ctrl-C 退出）")
        else:
            print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process(line)
                print(output)
            except KeyboardInterrupt:
                print("\n已退出")
                break
            except SyntaxError as e:
                print("语法错误: %s" % e)
            except TypeError as e:
                print("类型错误: %s" % e)
            except RecursionError:
                print("运行时错误: 递归深度超出限制")
            except Exception as e:
                print("运行时错误: %s" % e)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
