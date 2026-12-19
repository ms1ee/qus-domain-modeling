"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.buffer import Buffer
from src.expr import evaluate, global_env
from src.reader import parse, tokenize

try:
    import readline  # noqa: F401  (enables history and line editing when available)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False


_ERROR_LABELS = (
    (TypeError, "类型错误"),
    (NameError, "未定义的名称"),
    (ZeroDivisionError, "除零错误"),
    (RecursionError, "递归深度超出限制"),
)


class REPL:
    """Interactive environment.

    mode "normal" evaluates expressions; mode "read" only shows the Python
    representation (repr) of the parsed expression.
    """

    def __init__(self, mode: str = "normal"):
        self.mode = mode
        self.prompt = "PyCombinator> " if mode == "normal" else "PyCombinator[read]> "
        self.historyEnabled = _HISTORY_AVAILABLE
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C and Ctrl-D exit the program."""
        if self.mode == "read":
            print("PyCombinator 只读调试模式：显示表达式的 Python repr。")
        else:
            print("PyCombinator 解释器。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.handle(line)
            except KeyboardInterrupt:
                print("\n操作已被用户中断")

    def handle(self, line: str):
        """Parse and (in normal mode) evaluate one line, printing the outcome."""
        try:
            buf = Buffer(tokenize(line))
            expr = parse(buf)
            if buf.current() is not None:
                raise SyntaxError(f"多余的记号 '{buf.current()}'")
        except SyntaxError as exc:
            print(f"语法错误: {exc}")
            return

        if self.mode == "read":
            print(repr(expr))
            return

        try:
            value = evaluate(expr, self.env)
        except Exception as exc:  # report every runtime failure to the user
            label = "运行错误"
            for error_type, text in _ERROR_LABELS:
                if isinstance(exc, error_type):
                    label = text
                    break
            print(f"{label}: {exc}")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    mode = "read" if "--read" in argv else "normal"
    REPL(mode).run()


if __name__ == "__main__":
    main()
