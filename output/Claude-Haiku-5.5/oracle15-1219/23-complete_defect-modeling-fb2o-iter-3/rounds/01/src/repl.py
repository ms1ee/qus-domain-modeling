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
    import readline  # noqa: F401
except ImportError:
    pass


INCOMPLETE_MESSAGE = "Incomplete expression"


class REPL:
    """Interactive environment for the PyCombinator language."""

    def __init__(self, read_only=False, debug_mode=False):
        self.mode = "read" if read_only else "eval"
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...            "
        self.history = []
        self.debug_mode = debug_mode
        self.parsing_status = "空闲"
        self.env = global_env.copy()

    @staticmethod
    def format_value(value):
        """Format a runtime value for display."""
        if isinstance(value, Number):
            return str(value.value)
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
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = []
                    print("已取消未完成的输入")
                    continue
                print("再见!")
                break

            if not pending and not line.strip():
                continue

            if not pending:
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

            self.history.append(line)
            pending.append(line)
            source = " ".join(pending)
            try:
                self.process(source)
                pending = []
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE_MESSAGE:
                    continue
                print(self.format_error(exc))
                pending = []
            except KeyboardInterrupt:
                print("\n已中断当前解析或计算")
                pending = []
            except Exception as exc:  # noqa: BLE001
                print(self.format_error(exc))
                pending = []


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
