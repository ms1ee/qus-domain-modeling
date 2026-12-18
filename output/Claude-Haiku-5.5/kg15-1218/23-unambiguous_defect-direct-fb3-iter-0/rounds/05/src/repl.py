"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""

import re
import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read

INCOMPLETE = "Incomplete expression"
ASSIGN_PATTERN = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)(.*)", re.DOTALL)


def _collect_undefined(expr, env, bound, found):
    """Collect names referenced in expr that are neither bound nor in env."""
    if isinstance(expr, Name):
        if (
            expr.string not in bound
            and expr.string not in env
            and expr.string not in found
        ):
            found.append(expr.string)
    elif isinstance(expr, CallExpr):
        _collect_undefined(expr.operator, env, bound, found)
        for operand in expr.operands:
            _collect_undefined(operand, env, bound, found)
    elif isinstance(expr, LambdaExpr):
        _collect_undefined(expr.body, env, bound | set(expr.parameters), found)
    return found


class REPL:
    """The interactive read-eval-print loop."""

    def __init__(self, prompt="PyCombinator> ", read_only=False, env=None):
        self.prompt = prompt
        self.continuation_prompt = "... "
        self.read_only = read_only
        self.env = global_env.copy() if env is None else env

    def run(self):
        if self.read_only:
            print("只读调试模式：输入表达式后将显示其 repr 结果。")
        else:
            print("欢迎使用 PyCombinator 解释器！输入表达式后回车执行，"
                  "按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self._process(line)

    def _process(self, text):
        """Execute one statement, reading continuation lines when incomplete."""
        while True:
            try:
                self._execute(text)
                return
            except SyntaxError as e:
                if str(e) == INCOMPLETE:
                    try:
                        more = input(self.continuation_prompt)
                    except (EOFError, KeyboardInterrupt):
                        print("\n已取消输入。")
                        return
                    text = text + "\n" + more
                    continue
                print(f"语法错误：{e}")
                return
            except KeyboardInterrupt:
                print("\n已中断当前操作。")
                return
            except RecursionError:
                print("错误：递归深度超出限制。")
                return
            except TypeError as e:
                print(f"类型错误：{e}")
                return
            except (ArithmeticError, ValueError) as e:
                print(f"数学错误：{e}")
                return
            except Exception as e:
                print(f"运行时错误：{e}")
                return

    def _execute(self, text):
        match = ASSIGN_PATTERN.match(text)
        if match and match.group(1) != "lambda":
            name = match.group(1)
            expr = read(match.group(2))
            if self.read_only:
                print(repr(expr))
                return
            value = expr.eval(self.env)
            if value is None:
                self._report_undefined(expr)
                return
            self.env[name] = value
            return

        expr = read(text)
        if self.read_only:
            print(repr(expr))
            return
        value = expr.eval(self.env)
        if value is None:
            self._report_undefined(expr)
            return
        print(value)

    def _report_undefined(self, expr):
        names = _collect_undefined(expr, self.env, frozenset(), [])
        if names:
            print("错误：未定义的名称：" + ", ".join(names))
        else:
            print("错误：表达式求值失败。")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print("用法：python -m src.repl [--read]")
        return 1
    REPL(read_only="--read" in argv).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
