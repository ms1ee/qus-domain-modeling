"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Name, CallExpr, LambdaExpr, global_env
from src.reader import read

WELCOME = "PyCombinator 解释器。输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。"
READ_MODE_NOTICE = "已进入只读调试模式：显示表达式的 Python 表示 (repr)。"


def find_undefined(expr, env, bound=frozenset()):
    """Return a list of names referenced by expr that are neither in env nor bound."""
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return []
        return [expr.string]
    if isinstance(expr, CallExpr):
        result = find_undefined(expr.operator, env, bound)
        for operand in expr.operands:
            result.extend(find_undefined(operand, env, bound))
        return result
    if isinstance(expr, LambdaExpr):
        return find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return []


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "> "
        self.read_only = False
        self.env = global_env.copy()

    def handle(self, line):
        """Process one non-empty input line."""
        expr = read(line)
        if self.read_only:
            print(repr(expr))
            return
        value = expr.eval(self.env)
        if value is not None:
            print(value)
            return
        undefined = list(dict.fromkeys(find_undefined(expr, self.env)))
        if undefined:
            print("求值失败：未定义的名称 " + ", ".join(undefined))
        else:
            print("求值失败：表达式无法计算")

    def run(self):
        """Run the interactive loop until EOF or Ctrl-C at the prompt."""
        print(WELCOME)
        if self.read_only:
            print(READ_MODE_NOTICE)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            try:
                self.handle(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")
            except SyntaxError as e:
                print(f"语法错误：{e}")
            except TypeError as e:
                print(f"类型错误：{e}")
            except Exception as e:
                print(f"运行错误：{e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    repl.read_only = "--read" in argv
    repl.run()


if __name__ == "__main__":
    main()
