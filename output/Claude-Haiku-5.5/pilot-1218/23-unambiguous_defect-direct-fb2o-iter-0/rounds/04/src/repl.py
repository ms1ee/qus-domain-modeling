"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:
    import readline  # noqa: F401  (enables line editing and history when available)
except ImportError:
    pass

from src.expr import evaluate_expr, global_env
from src.reader import read

_ERROR_LABELS = (
    (SyntaxError, "语法错误"),
    (NameError, "名称错误"),
    (TypeError, "类型错误"),
    (ZeroDivisionError, "除零错误"),
    (RecursionError, "递归深度超限"),
    (ValueError, "数值错误"),
    (OverflowError, "数值错误"),
)

_WELCOME = (
    "欢迎使用 PyCombinator 解释器。\n"
    "输入表达式后回车即可执行，按 Ctrl-D 或 Ctrl-C 退出。"
)


def describe_error(exc):
    """Return a Chinese-labelled description of an exception."""
    label = "运行时错误"
    for exc_type, text in _ERROR_LABELS:
        if isinstance(exc, exc_type):
            label = text
            break
    return f"{label}: {exc}"


class REPL:
    """Command-line interactive environment.

    read_only: only parse the input and display its Python representation.
    debug: also display the Python representation before the result.

    The prompt and banner are only shown when standard input is an
    interactive terminal, so piped input produces clean, line-by-line output.
    """

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.debug = debug
        self.env = global_env.copy()

    def evaluate_line(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as exc:
            return f"语法错误: {exc}（输入无效，请检查表达式语法）"

        if self.read_only:
            return repr(expr)

        try:
            value = evaluate_expr(expr, self.env)
        except Exception as exc:  # KeyboardInterrupt is not an Exception subclass
            return describe_error(exc)

        output = str(value)
        if self.debug:
            output = f"Python表示: {expr!r}\n{output}"
        return output

    def run(self):
        """Run the loop until end of input (or Ctrl-C/Ctrl-D at the prompt)."""
        interactive = sys.stdin.isatty()
        if interactive:
            print(_WELCOME)
        while True:
            try:
                line = input(self.prompt if interactive else "")
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break
            if not line.strip():
                continue
            try:
                output = self.evaluate_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入，请重新输入。")
                continue
            print(output, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument("--read", action="store_true",
                        help="只读模式：解析表达式并显示其 Python 表示（repr）")
    parser.add_argument("--debug", action="store_true",
                        help="调试模式：同时显示表达式的 Python 表示")
    args = parser.parse_args(argv)
    REPL(read_only=args.read, debug=args.debug).run()


if __name__ == "__main__":
    main()
