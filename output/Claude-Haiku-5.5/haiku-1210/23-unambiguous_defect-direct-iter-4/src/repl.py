"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # interactive evaluation
    python -m src.repl --read     # read-only mode, shows repr of parsed expressions
"""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.expr import global_env, Name, CallExpr, LambdaExpr, Literal
from src.reader import read


def _collect_undefined(expr, env, bound, out):
    """Collect names used in expr that are neither bound nor in env."""
    if isinstance(expr, Name):
        if expr.string not in bound and expr.string not in env and expr.string not in out:
            out.append(expr.string)
    elif isinstance(expr, CallExpr):
        _collect_undefined(expr.operator, env, bound, out)
        for operand in expr.operands:
            _collect_undefined(operand, env, bound, out)
    elif isinstance(expr, LambdaExpr):
        _collect_undefined(expr.body, env, bound | set(expr.parameters), out)
    elif isinstance(expr, Literal):
        pass
    return out


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_mode = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_mode:
            print("只读调试模式: 将显示输入表达式的 Python repr 表示")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")
        print("再见！")

    def process(self, line):
        """Parse and (unless in read mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ArithmeticError as e:
            print(f"数值错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            undefined = _collect_undefined(expr, self.env, set(), [])
            if undefined:
                print(f"错误: 未定义的名称: {', '.join(undefined)}")
            else:
                print("错误: 表达式求值失败")
        else:
            print(value)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式环境")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式: 显示表达式的 Python repr 表示",
    )
    args = parser.parse_args(argv)
    sys.setrecursionlimit(10000)
    repl = REPL()
    repl.read_mode = args.read
    repl.run()


if __name__ == "__main__":
    main()
