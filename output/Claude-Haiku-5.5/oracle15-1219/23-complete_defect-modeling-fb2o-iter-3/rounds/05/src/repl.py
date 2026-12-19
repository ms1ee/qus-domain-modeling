"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # normal interactive mode
    python -m src.repl --read     # read-only mode: show repr of parsed expressions
    python -m src.repl --debug    # show repr of expressions before evaluating
"""

import sys

from src.reader import read
from src.expr import (
    global_env,
    eval_expr,
    Number,
    LambdaFunction,
    PrimitiveFunction,
)

try:  # Enable line editing and history when available.
    import readline as _readline
except ImportError:  # pragma: no cover - platform dependent
    _readline = None


COMMANDS = {":quit", ":exit", ":debug", ":help"}


class REPL:
    """Interactive environment for the PyCombinator language."""

    def __init__(self, read_only=False, debug_mode=False):
        self.mode = "read" if read_only else "eval"
        self.prompt = "PyCombinator> "
        self.history = []
        self.debug_mode = debug_mode
        self.parsing_status = "空闲"
        self.env = global_env.copy()

    @staticmethod
    def format_value(value):
        """Format a runtime value for display."""
        if isinstance(value, Number):
            number = value.value
            if isinstance(number, float) and number.is_integer():
                return str(int(number))
            return str(number)
        if isinstance(value, (LambdaFunction, PrimitiveFunction)):
            return str(value)
        return str(value)

    @staticmethod
    def format_error(exc):
        """Format an exception as a Chinese error message."""
        if isinstance(exc, SyntaxError):
            return f"语法错误: {exc}"
        if isinstance(exc, TypeError):
            return f"类型错误: {exc}"
        if isinstance(exc, NameError):
            return f"未定义错误: {exc}"
        if isinstance(exc, ZeroDivisionError):
            return "运行错误: 除数不能为零"
        if isinstance(exc, RecursionError):
            return "运行错误: 递归深度超出限制"
        return f"运行错误: {exc}"

    def add_history(self, line):
        """Record an input line in the session history and in readline's history."""
        self.history.append(line)
        if _readline is not None:
            try:
                _readline.add_history(line)
            except Exception:  # noqa: BLE001
                pass

    def process(self, source):
        """Parse and (unless in read-only mode) evaluate source, printing the result."""
        self.parsing_status = "解析中"
        try:
            expr = read(source)
        finally:
            self.parsing_status = "空闲"

        if self.mode == "read" or self.debug_mode:
            print(repr(expr))
        if self.mode == "read":
            return

        self.parsing_status = "求值中"
        try:
            value = eval_expr(expr, self.env)
        finally:
            self.parsing_status = "空闲"
        print(self.format_value(value))

    def _print_help(self):
        print("命令: :debug 切换调试模式, :help 显示帮助, :quit 退出")

    def run(self):
        """Start the interactive loop."""
        print("欢迎使用 PyCombinator 解释器。输入 :help 查看帮助，Ctrl-D 或 Ctrl-C 退出。")
        if self.mode == "read":
            print("已启用只读模式：将显示输入表达式的 repr。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                print("再见!")
                break

            if not line.strip():
                continue

            command = line.strip()
            if command in (":quit", ":exit"):
                print("再见!")
                break
            if command == ":debug":
                self.debug_mode = not self.debug_mode
                print(f"调试模式: {'开启' if self.debug_mode else '关闭'}")
                continue
            if command == ":help":
                self._print_help()
                continue
            if command.startswith(":"):
                print(f"无效命令: {command}，输入 :help 查看可用命令")
                continue

            self.add_history(line)
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前解析或计算")
            except Exception as exc:  # noqa: BLE001
                print(self.format_error(exc))
            finally:
                self.parsing_status = "空闲"


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    valid = {"--read", "--debug"}
    invalid = [a for a in args if a not in valid]
    if invalid:
        print(f"无效参数: {' '.join(invalid)}")
        print("用法: python -m src.repl [--read] [--debug]")
        return 2
    repl = REPL(read_only="--read" in args, debug_mode="--debug" in args)
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
