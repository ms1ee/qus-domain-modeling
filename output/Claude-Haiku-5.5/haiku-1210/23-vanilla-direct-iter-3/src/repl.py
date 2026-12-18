"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show the Python repr of expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None

from src.expr import Name, Literal, CallExpr, LambdaExpr, global_env
from src.reader import read


def find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither bound in env nor by a lambda."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        for sub in [expr.operator] + list(expr.operands):
            found = find_undefined(sub, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    if isinstance(expr, Literal):
        return None
    return None


class REPL:
    """The PyCombinator interactive environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.continuation_prompt = "... "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式：仅显示输入表达式的 Python 表示。")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            source = self._read_source()
            if source is None:
                print("再见！")
                break
            if not source.strip():
                continue
            self._execute(source)

    def _read_source(self):
        """Read one complete expression (possibly over several lines).

        Returns the source text, "" to skip, or None to exit.
        """
        lines = []
        prompt = self.prompt
        while True:
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                return None
            lines.append(line)
            source = "\n".join(lines)
            if not source.strip():
                return ""
            try:
                complete = self._is_complete(source)
            except KeyboardInterrupt:
                print("\n输入已中断")
                return ""
            if complete:
                return source
            prompt = self.continuation_prompt

    def _is_complete(self, source):
        try:
            read(source)
        except SyntaxError as err:
            return str(err) != "Incomplete expression"
        return True

    def _execute(self, source):
        print("正在解析...")
        try:
            expr = read(source)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as err:
            print(f"语法错误: {err}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except TypeError as err:
            print(f"类型错误: {err}")
            return
        except ZeroDivisionError as err:
            print(f"数学错误: {err}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except (ArithmeticError, ValueError) as err:
            print(f"数值错误: {err}")
            return
        except Exception as err:  # noqa: BLE001 - report any unexpected failure
            print(f"运行时错误: {err}")
            return

        if value is None:
            name = find_undefined(expr, self.env)
            if name is not None:
                print(f"名称错误: 未定义的名称 '{name}'")
            else:
                print("求值失败: 表达式无法得到结果")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
