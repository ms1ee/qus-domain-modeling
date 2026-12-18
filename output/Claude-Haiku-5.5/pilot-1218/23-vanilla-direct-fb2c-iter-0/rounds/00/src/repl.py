"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, evaluate

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass


def _format_error(error):
    if isinstance(error, SyntaxError):
        return f"语法错误: {error}"
    if isinstance(error, NameError):
        return f"名称错误: {error}"
    if isinstance(error, TypeError):
        return f"类型错误: {error}"
    if isinstance(error, ZeroDivisionError):
        return f"运行时错误: 除数不能为零 ({error})"
    return f"运行时错误: {error}"


class REPL:
    """Command-line interactive environment."""

    def __init__(self):
        self.prompt = '> '
        self.read_only = False
        self.env = global_env.copy()

    def parse(self, line):
        """Parse a line of input, displaying a parsing status indicator."""
        sys.stdout.write("解析中...")
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write("\r" + " " * len("解析中...") + "\r")
            sys.stdout.flush()

    def process(self, line):
        """Process one line of input and return the text to display."""
        expr = self.parse(line)
        if self.read_only:
            return repr(expr)
        value = evaluate(expr, self.env)
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        mode = "（只读调试模式）" if self.read_only else ""
        print(f"PyCombinator 解释器{mode}")
        print("输入表达式后回车执行，按 Ctrl-C 或 Ctrl-D 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                sys.stdout.write("\r\n已中断当前输入\n")
                continue
            except Exception as error:
                print(_format_error(error))
                continue
            print(output)
        print("再见！")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    repl = REPL()
    if '--read' in args:
        repl.read_only = True
    repl.run()


if __name__ == '__main__':
    main()
