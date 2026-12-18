"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # evaluate expressions
    python -m src.repl --read     # read-only debug mode: show repr of parsed expressions
    python -m src.repl --debug    # same as --read
"""

import sys

from src.reader import read
from src.expr import global_env, Name, CallExpr, LambdaExpr

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    readline = None

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
INCOMPLETE_MESSAGE = "Incomplete expression"


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither bound nor a parameter, or None."""
    if isinstance(expr, Name):
        if expr.string not in env and expr.string not in bound:
            return expr.string
        return None
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + expr.operands:
            found = _find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, mode="eval"):
        self.mode = mode
        self.history = []
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...          "
        self.env = global_env.copy()

    def _parse(self, source):
        """Parse source text. Returns (expr, error); error is a SyntaxError or None."""
        try:
            return read(source), None
        except SyntaxError as err:
            return None, err

    def _execute(self, expr):
        """Print the result of an expression according to the current mode."""
        if self.mode == "read":
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except RecursionError:
            print("求值错误: 递归深度超过上限")
            return
        except TypeError as err:
            print(f"类型错误: {err}")
            return
        except ZeroDivisionError as err:
            print(f"数学错误: {err}")
            return
        except Exception as err:
            print(f"求值错误: {err}")
            return
        if value is None:
            missing = _find_undefined(expr, self.env)
            if missing is not None:
                print(f"求值错误: 未定义的名称 '{missing}'")
            else:
                print("求值错误: 表达式中存在未定义的名称")
            return
        print(value)

    def run(self):
        """Start the interactive loop. Returns when the user exits."""
        print(BANNER)
        lines = []
        while True:
            prompt = self.prompt if not lines else self.continuation_prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                if lines:
                    lines = []
                    print("\n已取消当前输入")
                    continue
                print("\n再见!")
                break

            lines.append(line)
            source = "\n".join(lines)
            if not source.strip():
                lines = []
                continue

            try:
                expr, error = self._parse(source)
            except KeyboardInterrupt:
                lines = []
                print("\n解析已中断")
                continue

            if error is not None and str(error) == INCOMPLETE_MESSAGE:
                # Input continues on the next line.
                continue

            lines = []
            self.history.append(source)

            if error is not None:
                print(f"语法错误: {error}")
                continue

            try:
                self._execute(expr)
            except KeyboardInterrupt:
                print("\n执行已中断")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    known = {"--read", "--debug"}
    unknown = [arg for arg in args if arg not in known]
    if unknown:
        print(f"无效参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read | --debug]")
        return 2
    mode = "read" if args else "eval"
    sys.setrecursionlimit(5000)
    REPL(mode=mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
