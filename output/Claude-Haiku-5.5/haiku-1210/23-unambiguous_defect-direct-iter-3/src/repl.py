"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only debug mode (shows repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import CallExpr, LambdaExpr, Name, global_env
from src.reader import read

INCOMPLETE_MESSAGE = "Incomplete expression"


def find_undefined_names(expr, env):
    """Return the unbound names referenced by `expr`, in order of appearance."""
    found = []

    def walk(node, bound):
        if isinstance(node, Name):
            if node.string not in bound and node.string not in env and node.string not in found:
                found.append(node.string)
        elif isinstance(node, CallExpr):
            walk(node.operator, bound)
            for operand in node.operands:
                walk(operand, bound)
        elif isinstance(node, LambdaExpr):
            walk(node.body, bound | set(node.parameters))

    walk(expr, frozenset())
    return found


class REPL:
    """Interactive prompt for the PyCombinator language."""

    def __init__(self, prompt="PyCombinator> ", continuation_prompt="...        "):
        self.prompt = prompt
        self.continuation_prompt = continuation_prompt
        self.env = global_env.copy()

    def _print_banner(self, read_only):
        print("PyCombinator 解释器")
        if read_only:
            print("调试模式：输入表达式后显示其 Python repr 表示，不执行求值。")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

    def _report_syntax_error(self, error):
        print(f"语法错误: {error}")

    def _execute(self, expr, read_only):
        if read_only:
            print(repr(expr))
            return
        try:
            value = expr.eval(self.env)
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except ZeroDivisionError:
            print("数学错误: 除数不能为零")
            return
        except ArithmeticError as error:
            print(f"数学错误: {error}")
            return
        except ValueError as error:
            print(f"数值错误: {error}")
            return
        except RecursionError:
            print("递归深度超出限制")
            return
        if value is None:
            names = find_undefined_names(expr, self.env)
            if names:
                print(f"未定义的名称: {', '.join(names)}")
            else:
                print("求值失败: 表达式包含无效的调用")
            return
        print(value)

    def start(self, read_only=False):
        """Run the interactive loop until the user exits."""
        self._print_banner(read_only)
        pending = ""
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            pending = pending + "\n" + line if pending else line
            if not pending.strip():
                pending = ""
                continue

            print("解析中...")
            try:
                expr = read(pending)
            except SyntaxError as error:
                if str(error) == INCOMPLETE_MESSAGE:
                    # Keep collecting lines for multi-line input.
                    continue
                self._report_syntax_error(error)
                pending = ""
                continue
            except KeyboardInterrupt:
                print("\n已中断解析")
                pending = ""
                continue
            pending = ""

            try:
                self._execute(expr, read_only)
            except KeyboardInterrupt:
                print("\n已中断执行")


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print("用法: python -m src.repl [--read]")
            return 1
    REPL().start(read_only=read_only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
