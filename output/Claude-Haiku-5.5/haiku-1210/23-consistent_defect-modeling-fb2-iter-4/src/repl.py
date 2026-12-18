"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read

_ERROR_LABELS = (
    (SyntaxError, "语法错误"),
    (NameError, "未定义的名称"),
    (TypeError, "类型错误"),
    (ZeroDivisionError, "除零错误"),
    (RecursionError, "递归深度超出限制"),
    (OverflowError, "数值溢出"),
)


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, prompt: str = "> ", read_only: bool = False):
        self.prompt = prompt
        self.read_only = read_only
        self.mode = "read" if read_only else "eval"
        self.history = []
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C is pressed."""
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式: 将显示每个表达式的 Python 表示 (repr)。")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.history.append(line)
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n解析已被用户中断")
            except Exception as exc:  # report every error without crashing
                self.report_error(exc)

    def process(self, line: str):
        """Parse and (unless in read-only mode) evaluate one input line."""
        expr = read(line)
        if self.read_only:
            print(repr(expr))
            return
        value = expr.eval(self.env)
        if value is None:
            name = expr.string if isinstance(expr, Name) else "?"
            raise NameError(f"name '{name}' is not defined")
        print(value)

    def report_error(self, exc: Exception):
        """Print a formatted error message with a Chinese category label."""
        label = "运行错误"
        for error_type, text in _ERROR_LABELS:
            if isinstance(exc, error_type):
                label = text
                break
        print(f"[{label}] {exc}")
        position = getattr(exc, "position", None)
        if position is not None:
            print(f"  位置: 第 {position + 1} 列")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m src.repl",
        description="PyCombinator 解释器交互环境",
    )
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读模式: 仅解析表达式并显示其 Python repr",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
