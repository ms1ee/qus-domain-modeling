"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import math
import sys

from src.expr import CallExpr, LambdaExpr, Literal, Name, Number, global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables line editing and history when available)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first name in expr that is neither bound nor in env, or None."""
    if isinstance(expr, Literal):
        return None
    if isinstance(expr, Name):
        if expr.string in bound or expr.string in env:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = _find_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = _find_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _find_undefined(expr.body, env,
                               bound | frozenset(expr.parameters))
    return None


def _format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Number):
        v = value.value
        if isinstance(v, float) and math.isfinite(v) and v.is_integer():
            return str(int(v))
        return str(v)
    return str(value)


class REPL:
    """The interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.debug_mode = False
        self.history_enabled = _HISTORY_AVAILABLE
        self.parsing_status = "idle"

    def handle_line(self, line):
        """Parse and evaluate one line of input, printing the result."""
        self.parsing_status = "parsing"
        if self.debug_mode:
            print("正在解析...")
        try:
            expr = read(line)
        except KeyboardInterrupt:
            self.parsing_status = "interrupted"
            print("解析已被用户中断。")
            return
        except SyntaxError as e:
            self.parsing_status = "error"
            print(f"SyntaxError: {e} (语法错误)")
            return
        self.parsing_status = "done"

        if self.read_only:
            print(repr(expr))
            return
        if self.debug_mode:
            print(f"[调试] {expr!r}")

        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            print("RuntimeError: 求值已被用户中断。")
            return
        except TypeError as e:
            print(f"TypeError: {e} (类型错误)")
            return
        except RecursionError:
            print("RuntimeError: 递归层次过深 (运行时错误)")
            return
        except ZeroDivisionError:
            print("ZeroDivisionError: 除数为零 (运行时错误)")
            return
        except Exception as e:
            print(f"{type(e).__name__}: {e} (运行时错误)")
            return

        if value is None:
            name = _find_undefined(expr, global_env)
            if name is not None:
                print(f"NameError: 未定义的名称 '{name}' (未定义错误)")
            else:
                print("RuntimeError: 表达式无法求值 (求值失败)")
            return
        print(_format_value(value))

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C exits."""
        print("欢迎使用 PyCombinator 解释器。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)
        print("再见！")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument("--read", action="store_true",
                        help="只读模式：显示每个表达式的 repr 表示")
    parser.add_argument("--debug", action="store_true",
                        help="调试模式：显示解析与 AST 信息")
    args = parser.parse_args(argv)

    repl = REPL()
    repl.read_only = args.read
    repl.debug_mode = args.debug
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
