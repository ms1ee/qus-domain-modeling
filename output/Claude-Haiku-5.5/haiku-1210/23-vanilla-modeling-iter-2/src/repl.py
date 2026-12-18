"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = ">"
        self.read_only = read_only
        self.mode = "read" if read_only else "eval"
        self.history_enabled = True
        self.env = global_env.copy()

    def handle_line(self, line):
        """Process one line of input. Returns the printed output text."""
        try:
            expr = read(line)
        except SyntaxError as e:
            text = f"语法错误: {e}"
            print(text)
            return text

        if self.read_only:
            text = repr(expr)
            print(text)
            return text

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            text = f"类型错误: {e}"
            print(text)
            return text
        except Exception as e:  # runtime errors such as ZeroDivisionError
            text = f"运行时错误: {type(e).__name__}: {e}"
            print(text)
            return text

        if value is None:
            text = "未定义的名称: 表达式中包含未绑定的变量"
        else:
            text = str(value)
        print(text)
        return text

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        mode_text = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode_text})。按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(f"{self.prompt} ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
