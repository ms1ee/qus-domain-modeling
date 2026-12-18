"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:  # pragma: no cover
    pass

from src.reader import read
from src.expr import Name, global_env

ERROR_LABELS = {
    SyntaxError: "语法错误",
    NameError: "名称错误",
    TypeError: "类型错误",
    ZeroDivisionError: "运算错误",
    RecursionError: "递归深度超限",
    ValueError: "数值错误",
    OverflowError: "数值溢出",
}


def format_error(exc):
    """Format an exception as a Chinese-labelled error message."""
    label = ERROR_LABELS.get(type(exc), "运行错误")
    return f"{label} ({type(exc).__name__}): {exc}"


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self):
        self.prompt = "> "
        self.read_only_mode = False
        self.history_enabled = True
        self.env = global_env.copy()

    def process(self, line):
        """Process one line of input and return the text to display."""
        expr = read(line)
        if self.read_only_mode:
            return repr(expr)
        value = expr.eval(self.env)
        if value is None and isinstance(expr, Name):
            raise NameError(f"Undefined name: {expr.string}")
        if value is None:
            raise NameError("Undefined name")
        return str(value)

    def evaluate_line(self, line):
        """Run one line and return (success, output_text)."""
        try:
            return True, self.process(line)
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # noqa: BLE001 - report every failure to user
            return False, format_error(exc)

    def run(self):
        """Start the interactive loop."""
        if self.read_only_mode:
            print("PyCombinator 只读调试模式 (输入表达式查看其 Python 表示，Ctrl-D 退出)")
        else:
            print("PyCombinator 交互环境 (Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            try:
                success, output = self.evaluate_line(stripped)
            except KeyboardInterrupt:
                print("\n解析已被用户中断")
                continue
            if success:
                print(output)
            else:
                print(f"错误: {output}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    repl.read_only_mode = "--read" in argv
    repl.run()


if __name__ == "__main__":
    main()
