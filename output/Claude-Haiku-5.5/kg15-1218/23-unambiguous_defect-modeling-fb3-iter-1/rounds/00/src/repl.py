"""Interactive read-eval-print loop for PyCombinator."""
import argparse
import sys

from src.reader import read
from src.expr import (
    global_env,
    Number,
    LambdaFunction,
    PrimitiveFunction,
    check_value,
)

try:
    import readline  # noqa: F401  (enables line editing and history if available)
    HAS_READLINE = True
except ImportError:
    HAS_READLINE = False


def format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Number):
        return str(value)
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return str(value)
    return repr(value)


def describe_error(exc):
    """Return a Chinese description of an exception."""
    if isinstance(exc, SyntaxError):
        return f"语法错误: {exc}"
    if isinstance(exc, TypeError):
        return f"类型错误: {exc}"
    if isinstance(exc, NameError):
        return f"名称错误: {exc}"
    if isinstance(exc, ZeroDivisionError):
        return "数学错误: 除数不能为零"
    if isinstance(exc, RecursionError):
        return "递归深度超出限制"
    if isinstance(exc, (ValueError, OverflowError)):
        return f"数值错误: {exc}"
    return f"运行时错误: {exc}"


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, prompt="PyCombinator> ", read_only=False, history_enabled=True):
        self.prompt = prompt
        self.read_only = read_only
        self.history_enabled = history_enabled
        self.history = []

    def process(self, line):
        """Parse (and, unless in read-only mode, evaluate) one line.

        Returns the text to display.
        """
        expr = read(line)
        if self.read_only:
            return repr(expr)
        value = check_value(expr.eval(global_env.copy()), expr)
        return format_value(value)

    def _record_history(self, line):
        if self.history_enabled:
            self.history.append(line)
            if HAS_READLINE:
                try:
                    readline.add_history(line)
                except Exception:
                    pass

    def run(self):
        """Run the interactive loop until Ctrl-C or Ctrl-D."""
        mode = "只读(调试)模式" if self.read_only else "求值模式"
        print(f"PyCombinator 解释器 - {mode}")
        print("输入表达式后回车执行，按 Ctrl-C 或 Ctrl-D 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue
            if line in ("exit", "quit"):
                break
            self._record_history(line)
            try:
                print(self.process(line))
            except KeyboardInterrupt:
                print("\n已中断")
            except Exception as exc:  # report all errors to the user
                print(describe_error(exc), file=sys.stdout)
        print("再见!")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式的 Python repr 表示",
    )
    args = parser.parse_args(argv)
    prompt = "PyCombinator(read)> " if args.read else "PyCombinator> "
    repl = REPL(prompt=prompt, read_only=args.read)
    repl.run()


if __name__ == "__main__":
    main()
