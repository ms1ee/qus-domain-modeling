"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name, Literal, CallExpr, LambdaExpr

_INCOMPLETE = "Incomplete expression"


def _collect_undefined(expr, env, bound, out):
    """Collect names used in expr that are neither bound nor defined in env."""
    if isinstance(expr, Name):
        name = expr.string
        if name not in bound and name not in env and name not in out:
            out.append(name)
    elif isinstance(expr, CallExpr):
        _collect_undefined(expr.operator, env, bound, out)
        for operand in expr.operands:
            _collect_undefined(operand, env, bound, out)
    elif isinstance(expr, LambdaExpr):
        _collect_undefined(expr.body, env, frozenset(bound | set(expr.parameters)), out)
    elif isinstance(expr, Literal):
        return


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器（{mode}）。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self._handle_line(line)
            except EOFError:
                print()
                break

    def _parse(self, text):
        """Parse text, prompting for continuation lines while incomplete."""
        while True:
            try:
                return read(text)
            except SyntaxError as e:
                if str(e) != _INCOMPLETE:
                    raise
            text += "\n" + input("... ")

    def _handle_line(self, line):
        print("正在解析...")
        try:
            expr = self._parse(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            result = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n执行已被用户中断")
            return
        except RecursionError:
            print("运行错误：递归深度超出限制")
            return
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except Exception as e:
            print(f"运行错误：{type(e).__name__}: {e}")
            return

        if result is None:
            self._report_failure(expr)
            return
        print(result)

    def _report_failure(self, expr):
        undefined = []
        _collect_undefined(expr, self.env, frozenset(), undefined)
        if undefined:
            print(f"名称错误：未定义的名称 '{undefined[0]}'")
        else:
            print("求值失败：表达式无法求值")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
