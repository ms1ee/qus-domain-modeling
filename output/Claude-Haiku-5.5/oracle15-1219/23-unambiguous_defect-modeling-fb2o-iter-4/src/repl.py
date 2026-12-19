"""Interactive read-eval-print loop for PyCombinator."""

import math
import re
import sys

from src.reader import read
from src.expr import global_env, Name, Number

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    readline = None

DEFINE_PATTERN = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)(.*)$', re.S)


def describe_error(exc):
    """Return a Chinese category label for an exception."""
    if isinstance(exc, SyntaxError):
        return "语法错误"
    if isinstance(exc, NameError):
        return "名称错误"
    if isinstance(exc, TypeError):
        return "类型错误（类型不匹配）"
    if isinstance(exc, (ZeroDivisionError, ValueError, OverflowError)):
        return "数值错误"
    if isinstance(exc, RecursionError):
        return "递归深度超出限制"
    return "运行时错误"


def format_error(exc):
    """Format an exception as a user-facing message."""
    return f"错误 [{describe_error(exc)}]: {exc}"


def format_value(value):
    """Format a runtime value for display.

    Integral floats are shown without a trailing '.0' (e.g. 6/2 -> 3).
    """
    if isinstance(value, Number):
        number = value.value
        if isinstance(number, float) and math.isfinite(number) and number.is_integer():
            return str(int(number))
        return str(number)
    return str(value)


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.historyEnabled = readline is not None
        self.readOnlyMode = read_only
        self.debugMode = debug
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C."""
        mode = []
        if self.readOnlyMode:
            mode.append("只读解析模式")
        if self.debugMode:
            mode.append("调试模式")
        print("PyCombinator 解释器" + (f" ({', '.join(mode)})" if mode else ""))
        print("按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")
                continue
            except Exception as exc:
                print(format_error(exc))
                continue
            if output is not None:
                print(output)
        print("再见！")

    def process_line(self, line):
        """Process one line of input and return the text to display (or None)."""
        if self.readOnlyMode:
            return repr(read(line))
        match = DEFINE_PATTERN.match(line)
        if match:
            name = match.group(1)
            value = self._evaluate(match.group(2))
            self.env[name] = value
            return f"{name} = {format_value(value)}"
        return format_value(self._evaluate(line))

    def _evaluate(self, text):
        expr = read(text)
        if self.debugMode:
            print(f"[调试] 表达式: {expr!r}")
        value = expr.eval(self.env)
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"未定义的名称 '{expr.string}'")
            raise NameError("未定义的名称")
        if self.debugMode:
            print(f"[调试] 结果: {value!r}")
        return value


def main(argv=None):
    """Command-line entry point: python -m src.repl [--read] [--debug]."""
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL(read_only="--read" in args, debug="--debug" in args)
    repl.run()


if __name__ == "__main__":
    main()
