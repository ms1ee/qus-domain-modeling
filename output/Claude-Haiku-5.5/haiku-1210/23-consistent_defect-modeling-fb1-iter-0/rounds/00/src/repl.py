"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read, INCOMPLETE

ERROR_LABELS = (
    (SyntaxError, "语法错误"),
    (NameError, "名称错误"),
    (TypeError, "类型错误"),
    (ZeroDivisionError, "除零错误"),
    (RecursionError, "递归深度超出限制"),
)


class REPL:
    """Interactive environment for the PyCombinator language."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.continuation_prompt = "... "
        self.read_only = read_only
        self.history = []
        self.env = global_env.copy()

    def _format_error(self, error):
        for error_type, label in ERROR_LABELS:
            if isinstance(error, error_type):
                return f"{label}: {error}"
        return f"运行时错误: {error}"

    def _undefined_text(self, expr):
        if isinstance(expr, Name):
            return f"未定义的名称: {expr.string}"
        return "未定义的名称"

    def execute(self, expr):
        """Evaluate a parsed expression and return the output text."""
        if self.read_only:
            return repr(expr)
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            return "执行已中断"
        except Exception as error:
            return self._format_error(error)
        if value is None:
            return f"名称错误: {self._undefined_text(expr)}"
        return str(value)

    def evaluate_line(self, source):
        """Parse and execute a complete source string, returning output text."""
        try:
            expr = read(source)
        except KeyboardInterrupt:
            return "解析已中断"
        except SyntaxError as error:
            return self._format_error(error)
        self.history.append(source)
        return self.execute(expr)

    def _print_banner(self):
        print("PyCombinator 解释器")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        if self.read_only:
            print("只读调试模式：将显示表达式的 Python repr 表示。")

    def run(self):
        """Start the interactive loop."""
        self._print_banner()
        pending = []
        while True:
            try:
                line = input(self.continuation_prompt if pending else self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not pending and not line.strip():
                continue
            pending.append(line)
            source = "\n".join(pending)
            try:
                expr = read(source)
            except KeyboardInterrupt:
                print("\n解析已中断")
                pending = []
                continue
            except SyntaxError as error:
                if str(error) == INCOMPLETE:
                    continue
                print(self._format_error(error))
                pending = []
                continue
            pending = []
            self.history.append(source)
            print(self.execute(expr))


def main(argv=None):
    """Entry point: python -m src.repl [--read]."""
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = "--read" in args
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
