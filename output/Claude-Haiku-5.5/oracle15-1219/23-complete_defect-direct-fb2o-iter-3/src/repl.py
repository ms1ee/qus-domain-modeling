"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr, Literal


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first name used in expr that is neither in env nor bound."""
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
    if isinstance(expr, Literal):
        return None
    return None


def _error(kind, message):
    return f"错误: {kind}: {message}"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "pyc> "
        self.read_only = read_only
        self.env = global_env.copy()

    def process(self, line):
        """Parse and (unless read-only) evaluate one line; return output text."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return _error("语法错误 SyntaxError", e)

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            return _error("类型错误 TypeError", e)
        except ZeroDivisionError as e:
            return _error("数学错误 ZeroDivisionError", e)
        except RecursionError:
            return _error("运行时错误 RecursionError", "递归深度超出限制")
        except NameError as e:
            return _error("未定义的名称 NameError", e)
        except Exception as e:
            return _error("运行时错误 RuntimeError", e)

        if value is None:
            name = _find_undefined(expr, self.env)
            if name is not None:
                return _error("未定义的名称 NameError", f"name '{name}' is not defined")
            return _error("未定义的名称 NameError", "表达式包含未定义的变量")
        return str(value)

    def run(self):
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                break
            if not line.strip():
                continue
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                break
            print(output)
            sys.stdout.flush()


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
