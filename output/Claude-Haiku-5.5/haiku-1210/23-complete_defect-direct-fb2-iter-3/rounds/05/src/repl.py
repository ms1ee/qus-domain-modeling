"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl           interactive mode
    python -m src.repl --read    read-only mode (prints repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr

_INCOMPLETE = "Incomplete expression"


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first lexically unresolved name in expr, or None."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + list(expr.operands):
            found = _find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, frozenset(bound) | frozenset(expr.parameters))
    return None


def _format_error(label, error_type, message):
    """Format an error line: Chinese label, Python error type, and message."""
    return f"{label} ({error_type}): {message}"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = False
        self.env = global_env.copy()

    def process(self, expr):
        """Evaluate a parsed expression and display the result."""
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except RecursionError:
            print(_format_error("运行时错误", "RecursionError", "maximum recursion depth exceeded"))
            return
        except TypeError as e:
            print(_format_error("类型错误", "TypeError", e))
            return
        except ZeroDivisionError as e:
            print(_format_error("运行时错误", "ZeroDivisionError", e))
            return
        except Exception as e:
            print(_format_error("运行时错误", type(e).__name__, e))
            return
        if value is None:
            name = _find_undefined(expr, self.env)
            if name is not None:
                print(_format_error("未定义的名称", "NameError", f"name '{name}' is not defined"))
            else:
                print(_format_error("求值失败", "EvaluationError", "expression produced no value"))
            return
        print(value)

    def run(self):
        """Start the interactive loop until EOF or Ctrl-C."""
        interactive = sys.stdin.isatty()
        if interactive:
            print("PyCombinator 解释器 (Ctrl-D 或 Ctrl-C 退出)")
            if self.read_only:
                print("只读模式: 显示表达式的 repr 表示")
        pending = None
        while True:
            if interactive:
                prompt = self.continuation_prompt if pending is not None else self.prompt
            else:
                prompt = ""
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                    print("再见!")
                break

            if pending is None and not line.strip():
                continue

            text = line if pending is None else pending + "\n" + line
            try:
                expr = read(text)
            except SyntaxError as e:
                if str(e) == _INCOMPLETE:
                    pending = text
                    continue
                print(_format_error("语法错误", "SyntaxError", e))
                pending = None
                continue
            pending = None

            try:
                self.process(expr)
            except KeyboardInterrupt:
                print("\n已中断")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    repl = REPL()
    if "--read" in argv:
        repl.read_only = True
    repl.run()


if __name__ == "__main__":
    main()
