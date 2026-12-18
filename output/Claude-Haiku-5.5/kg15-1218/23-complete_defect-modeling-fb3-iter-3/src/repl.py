"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    readline = None

from src.expr import (
    CallExpr,
    LambdaExpr,
    Literal,
    Name,
    global_env,
)
from src.reader import read

_SYNTAX_MESSAGES = {
    "Incomplete expression": "表达式不完整",
}


def _first_undefined(expr, env, bound=frozenset()):
    """Return the first name that would evaluate to undefined, or None."""
    if isinstance(expr, Literal):
        return None
    if isinstance(expr, Name):
        if expr.string in env or expr.string in bound:
            return None
        return expr.string
    if isinstance(expr, CallExpr):
        found = _first_undefined(expr.operator, env, bound)
        if found is not None:
            return found
        for operand in expr.operands:
            found = _first_undefined(operand, env, bound)
            if found is not None:
                return found
        return None
    if isinstance(expr, LambdaExpr):
        return _first_undefined(expr.body, env, bound | frozenset(expr.parameters))
    return None


class REPL:
    """Read-eval-print loop; constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.mode = "normal"
        self.read_only = False
        self.history = []
        self.status = "idle"

    def _interactive(self):
        try:
            return sys.stdin.isatty() and sys.stdout.isatty()
        except (AttributeError, ValueError):
            return False

    def _show_status(self, text):
        if self._interactive():
            sys.stdout.write(f"\r{text}")
            sys.stdout.flush()

    def _clear_status(self, text):
        if self._interactive():
            sys.stdout.write("\r" + " " * len(text) + "\r")
            sys.stdout.flush()

    def _syntax_error_message(self, text, err):
        reason = str(err)
        reason = _SYNTAX_MESSAGES.get(reason, reason)
        message = f"语法错误：{reason}"
        offset = getattr(err, "offset", None)
        if offset:
            message += f"\n  {text}\n  {' ' * (offset - 1)}^ 位置：第 {offset} 列"
        return message

    def _format_value(self, value):
        return str(value)

    def process(self, line):
        """Process one line of input and return the text to display (or None)."""
        text = line.strip()
        if not text:
            return None
        self.history.append(text)

        self.status = "parsing"
        self._show_status("解析中...")
        try:
            expr = read(text)
        except SyntaxError as err:
            self._clear_status("解析中...")
            self.status = "error"
            return self._syntax_error_message(text, err)
        self._clear_status("解析中...")

        if self.read_only:
            self.status = "done"
            return repr(expr)

        env = global_env.copy()
        missing = _first_undefined(expr, env)
        if missing is not None:
            self.status = "error"
            return f"错误：未定义的名称 '{missing}'"

        self.status = "evaluating"
        try:
            value = expr.eval(env)
        except TypeError as err:
            self.status = "error"
            return f"类型错误：{err}"
        except ZeroDivisionError as err:
            self.status = "error"
            return f"数学错误：{err}"
        except RecursionError:
            self.status = "error"
            return "运行时错误：递归深度超出限制"
        except Exception as err:  # pragma: no cover - defensive
            self.status = "error"
            return f"运行时错误：{err}"

        self.status = "done"
        if value is None:
            return "错误：表达式无法求值（存在未定义的名称）"
        return self._format_value(value)

    def run(self):
        interactive = self._interactive()
        if interactive:
            print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
            if self.read_only:
                print("只读调试模式：显示表达式的 Python repr 表示")
        while True:
            try:
                line = input(self.prompt if interactive else "")
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                self._clear_status("解析中...")
                print("\n已中断当前输入")
                self.status = "interrupted"
                continue
            if output is not None:
                print(output)
        if interactive:
            print("再见！")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    repl = REPL()
    for arg in argv:
        if arg in ("--read", "-r"):
            repl.read_only = True
        elif arg in ("-h", "--help"):
            print("用法：python -m src.repl [--read]")
            print("  --read, -r  只读调试模式，显示表达式的 repr")
            return 0
        else:
            print(f"未知参数：{arg}", file=sys.stderr)
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
