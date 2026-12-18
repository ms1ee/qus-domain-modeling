"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables line editing and history)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, evaluate_expr

_ERROR_LABELS = {
    SyntaxError: "语法错误",
    TypeError: "类型错误",
    NameError: "名称错误",
    ZeroDivisionError: "除零错误",
}


def _error_label(e):
    for exc_type, name in _ERROR_LABELS.items():
        if isinstance(e, exc_type):
            return name
    return "运行错误"


def _report_error(message):
    """Write an error message to stderr so results and errors are separated."""
    print(message, file=sys.stderr)


class REPL:
    """Interactive PyCombinator environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _interactive(self):
        try:
            return sys.stdin.isatty()
        except (AttributeError, ValueError):
            return False

    def run(self):
        """Start the interactive loop until the user exits."""
        interactive = self._interactive()
        if interactive:
            if self.read_only:
                print("PyCombinator 只读模式：输入表达式后显示其 Python 表示。")
            else:
                print("欢迎使用 PyCombinator 解释器。输入表达式并回车执行。")
            print("按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                    print("再见！")
                break
            if not line.strip():
                continue
            try:
                self.handle(line)
            except KeyboardInterrupt:
                _report_error("\n已中断当前操作。")

    def handle(self, line):
        """Parse and (unless in read-only mode) evaluate one input."""
        source = line
        while True:
            try:
                expr = read(source)
                break
            except SyntaxError as e:
                if str(e) != "Incomplete expression":
                    _report_error(f"语法错误: {e}")
                    return
                try:
                    source += "\n" + input(self.continuation_prompt)
                except EOFError:
                    print()
                    _report_error(f"语法错误: {e}")
                    return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate_expr(expr, self.env)
        except Exception as e:
            _report_error(f"{_error_label(e)}: {e}")
            return
        print(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = "--read" in args
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
