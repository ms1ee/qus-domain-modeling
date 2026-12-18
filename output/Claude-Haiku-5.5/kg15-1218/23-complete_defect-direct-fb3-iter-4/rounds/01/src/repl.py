"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show the repr of parsed expressions
"""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read

ERROR_KINDS = {
    SyntaxError: "语法错误",
    NameError: "名称错误",
    TypeError: "类型错误",
    ZeroDivisionError: "数学错误",
    RecursionError: "递归深度超出限制",
}


def format_error(exc):
    kind = ERROR_KINDS.get(type(exc), "运行时错误")
    message = exc.args[0] if exc.args else str(exc)
    return f"错误[{kind}]：{message}"


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def evaluate(self, line):
        """Parse the line and return the output text.

        In read-only mode, returns the repr of the parsed expression.
        Otherwise evaluates it and returns the str of the resulting value.
        """
        print("[解析中...]", file=sys.stderr, flush=True)
        expr = read(line)
        if self.read_only:
            return repr(expr)
        value = expr.eval(self.env)
        if value is None:
            raise NameError("表达式中存在未定义的名称")
        return str(value)

    def run(self):
        print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        if self.read_only:
            print("只读模式：显示表达式的 Python 表示。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            try:
                output = self.evaluate(line)
            except KeyboardInterrupt:
                print("\n解析已中断。")
                continue
            except Exception as exc:  # report any error and keep running
                print(format_error(exc))
                continue
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator REPL")
    parser.add_argument(
        "--read",
        action="store_true",
        help="read-only mode: display the repr of parsed expressions",
    )
    args = parser.parse_args(argv)
    sys.setrecursionlimit(5000)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
