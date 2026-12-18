"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive mode
    python -m src.repl --read   # read-only mode: show the repr of parsed expressions
"""

import argparse
import sys

try:  # enables history and line editing where available
    import readline  # noqa: F401
except ImportError:
    pass

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read


def _find_undefined(expr, env, bound=frozenset()):
    """Return the name of the first undefined variable in expr, or None."""
    if isinstance(expr, Name):
        if expr.string not in env and expr.string not in bound:
            return expr.string
        return None
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + list(expr.operands):
            found = _find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env, bound | set(expr.parameters))
    return None


class REPL:
    """Prompt-based interpreter loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _read_expression(self):
        """Read one complete expression from the user.

        Returns the parsed Expr, or None if the input was empty, cancelled,
        or invalid (an error message is printed in the invalid case).
        Raises EOFError or KeyboardInterrupt when the user wants to exit.
        """
        lines = []
        prompt = self.prompt
        while True:
            try:
                line = input(prompt)
            except KeyboardInterrupt:
                if not lines:
                    raise
                print()
                return None
            if not lines and not line.strip():
                return None
            lines.append(line)
            text = "\n".join(lines)
            try:
                return read(text)
            except SyntaxError as exc:
                if str(exc) == "Incomplete expression":
                    prompt = self.continuation_prompt
                    continue
                print(f"语法错误：{exc}")
                return None

    def _evaluate(self, expr):
        """Evaluate an expression and print the result or a friendly error."""
        undefined = _find_undefined(expr, self.env)
        if undefined is not None:
            print(f"错误：未定义的变量 '{undefined}'")
            return
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n计算已被中断")
            return
        except RecursionError:
            print("错误：递归深度超出限制")
            return
        except TypeError as exc:
            print(f"类型错误：{exc}")
            return
        except ZeroDivisionError as exc:
            print(f"数学错误：{exc}")
            return
        except Exception as exc:  # any other runtime failure
            print(f"运行错误：{exc}")
            return
        if value is None:
            print("错误：表达式中包含未定义的名称")
        else:
            print(value)

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C is pressed."""
        if not self.read_only:
            print("欢迎使用 PyCombinator 解释器。输入表达式后回车执行，"
                  "按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                expr = self._read_expression()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if expr is None:
                continue
            if self.read_only:
                print(repr(expr))
            else:
                self._evaluate(expr)
        if not self.read_only:
            print("再见！")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read", action="store_true",
        help="只读模式：解析表达式并显示其 Python repr 表示，不执行")
    args = parser.parse_args(argv)
    sys.setrecursionlimit(5000)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
