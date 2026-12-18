"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    readline = None

from src.reader import read, INCOMPLETE
from src.expr import (global_env, Number, Name, CallExpr, LambdaExpr,
                      LambdaValue, PrimitiveFunction)

BANNER = ("欢迎使用 PyCombinator 解释器。输入表达式后回车执行，"
          "按 Ctrl-D 或 Ctrl-C 退出。")


def _undefined_names(expr, env, bound=()):
    """Collect unbound names referenced by an expression (in order, unique)."""
    found = []

    def walk(node, bound_names):
        if isinstance(node, Name):
            if node.string not in env and node.string not in bound_names:
                if node.string not in found:
                    found.append(node.string)
        elif isinstance(node, CallExpr):
            walk(node.operator, bound_names)
            for operand in node.operands:
                walk(operand, bound_names)
        elif isinstance(node, LambdaExpr):
            walk(node.body, bound_names + tuple(node.parameters))

    walk(expr, tuple(bound))
    return found


def format_value(value):
    """Format a runtime value for display."""
    return str(value)


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.debug_mode = debug
        self.read_only_mode = read_only
        self.history_enabled = readline is not None
        self.env = global_env.copy()

    def evaluate(self, expr):
        """Evaluate a parsed expression and return the text to display."""
        if self.read_only_mode:
            return repr(expr)

        prefix = f"[调试] {expr!r}\n" if self.debug_mode else ""
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            return "已中断计算"
        except RecursionError:
            return "运行错误: 递归深度超过上限"
        except ZeroDivisionError as e:
            return f"数学错误: 除数不能为零 ({e})"
        except TypeError as e:
            return f"类型错误: {e}"
        except (ValueError, OverflowError, ArithmeticError) as e:
            return f"数值错误: {e}"
        except Exception as e:  # defensive: report anything unexpected
            return f"运行错误: {e}"

        if value is None:
            names = _undefined_names(expr, self.env)
            if names:
                return prefix + "未定义的名称: " + ", ".join(names)
            return prefix + "错误: 表达式无法求值"
        return prefix + format_value(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits."""
        print(BANNER)
        pending = ""
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not pending and not line.strip():
                continue

            source = pending + line + "\n"
            try:
                expr = read(source)
            except SyntaxError as e:
                if str(e) == INCOMPLETE:
                    pending = source
                    continue
                pending = ""
                print(f"语法错误: {e}")
                continue
            except KeyboardInterrupt:
                pending = ""
                print("\n已中断解析")
                continue

            pending = ""
            print(self.evaluate(expr))
        print("再见！")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器交互环境")
    parser.add_argument("--read", action="store_true",
                        help="只读模式：解析表达式并显示其 repr，不执行")
    parser.add_argument("--debug", action="store_true",
                        help="调试模式：显示表达式的 Python 表示")
    args = parser.parse_args(argv)

    sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))
    REPL(read_only=args.read, debug=args.debug).run()


if __name__ == "__main__":
    main()
