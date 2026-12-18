"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:  # Enables line editing and history for input() when available.
    import readline  # noqa: F401
except ImportError:  # pragma: no cover
    pass

from src.expr import (
    Name,
    CallExpr,
    LambdaExpr,
    Value,
    global_env,
)
from src.reader import read


def _find_undefined(expr, env, bound=frozenset()):
    """Return the first name referenced by expr that is neither bound nor in env."""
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
        return _find_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


def format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Value):
        return str(value)
    return repr(value)


def format_error(label, kind, message):
    """Format an error line: Chinese label, English exception kind and message."""
    return f"{label}（{kind}）：{message}"


def format_syntax_error(source, exc):
    """Format a syntax error with the offending input, a caret, and location."""
    column = getattr(exc, "offset", None) or 1
    column = max(1, column)
    lines = [
        format_error("语法错误", "SyntaxError", exc.msg if hasattr(exc, "msg") else exc),
        f"  {source}",
        "  " + " " * (column - 1) + "^",
        f"位置：第 1 行，第 {column} 列",
    ]
    return "\n".join(lines)


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.history = []
        self.read_only = read_only
        self.debug_mode = debug
        self.env = global_env.copy()

    def banner(self):
        if self.read_only:
            return "PyCombinator 只读调试模式：输入表达式将显示其 Python 表示。(Ctrl-D / Ctrl-C 退出)"
        return "PyCombinator 解释器 (输入 exit 或按 Ctrl-D / Ctrl-C 退出)"

    def evaluate_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line. Returns output text."""
        try:
            expr = read(line)
        except SyntaxError as exc:
            return format_syntax_error(line, exc)

        if self.read_only:
            return repr(expr)

        lines = []
        if self.debug_mode:
            lines.append(f"[调试] 表达式: {expr!r}")

        undefined = _find_undefined(expr, self.env)
        if undefined is not None:
            lines.append(format_error(
                "错误：未定义的变量 '" + undefined + "'",
                "NameError",
                f"name '{undefined}' is not defined",
            ))
            return "\n".join(lines)

        try:
            value = expr.eval(self.env)
        except TypeError as exc:
            lines.append(format_error("类型错误", "TypeError", exc))
            return "\n".join(lines)
        except ZeroDivisionError as exc:
            lines.append(format_error("数学错误", "ZeroDivisionError", exc))
            return "\n".join(lines)
        except (ValueError, OverflowError) as exc:
            lines.append(format_error("数值错误", "ValueError", exc))
            return "\n".join(lines)
        except RecursionError:
            lines.append(format_error(
                "错误：递归深度超出限制", "RecursionError", "maximum recursion depth exceeded"
            ))
            return "\n".join(lines)
        except Exception as exc:  # defensive: never crash the REPL
            lines.append(format_error("运行时错误", type(exc).__name__, exc))
            return "\n".join(lines)

        if value is None:
            lines.append(format_error(
                "错误：表达式包含未定义的变量", "NameError", "undefined name in expression"
            ))
        else:
            lines.append(format_value(value))
        return "\n".join(lines)

    def run(self):
        """Start the interactive loop. Exits on EOF (Ctrl-D) or interrupt (Ctrl-C)."""
        print(self.banner())
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                print("再见！")
                break
            except KeyboardInterrupt:
                print()
                print("再见！")
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                print("再见！")
                break

            self.history.append(stripped)
            try:
                output = self.evaluate_line(stripped)
            except KeyboardInterrupt:
                print()
                print("再见！")
                break
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式的 Python 表示而不执行",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="调试模式：额外显示表达式的 Python 表示",
    )
    args = parser.parse_args(argv)
    repl = REPL(read_only=args.read, debug=args.debug)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
