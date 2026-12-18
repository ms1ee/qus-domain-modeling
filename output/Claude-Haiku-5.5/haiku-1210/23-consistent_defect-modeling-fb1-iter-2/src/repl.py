"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import evaluate, global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None

_CONTINUATION_PROMPT = "... "
_INCOMPLETE_MESSAGE = "Incomplete expression"

_ERROR_LABELS = {
    TypeError: "类型错误",
    NameError: "名称错误",
    ValueError: "值错误",
    ZeroDivisionError: "除零错误",
    OverflowError: "溢出错误",
    RecursionError: "递归错误",
}


class REPL:
    """Command-line interactive environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.history_enabled = readline is not None
        self.env = global_env.copy()

    def run(self):
        """Run the read-eval-print loop until Ctrl-D or Ctrl-C at the prompt."""
        self._print_banner()
        while True:
            try:
                text = self._read_input()
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print("\n再见！")
                break
            if not text.strip():
                continue
            self.process(text)

    def _print_banner(self):
        print("PyCombinator 解释器")
        if self.read_only:
            print("只读模式：输入表达式后将显示其 Python repr 形式。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")

    def _read_input(self):
        """Read one complete expression, possibly spanning several lines."""
        lines = []
        prompt = self.prompt
        while True:
            try:
                line = input(prompt)
            except KeyboardInterrupt:
                if lines:
                    print("\n已取消当前输入")
                    return ""
                raise
            lines.append(line)
            text = "\n".join(lines)
            if not text.strip():
                return ""
            try:
                read(text)
            except SyntaxError as error:
                if str(error) == _INCOMPLETE_MESSAGE:
                    prompt = _CONTINUATION_PROMPT
                    continue
            return text

    def process(self, text):
        """Parse and evaluate one input, printing the result or an error."""
        try:
            expr = read(text)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return
        except KeyboardInterrupt:
            print("\n解析已中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate(expr, self.env)
        except KeyboardInterrupt:
            print("\n求值已中断")
            return
        except Exception as error:
            label = _ERROR_LABELS.get(type(error), "运行时错误")
            print(f"{label}: {error}")
            return
        print(value)


def main(argv=None):
    """Entry point for ``python -m src.repl [--read]``."""
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = "--read" in args
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
