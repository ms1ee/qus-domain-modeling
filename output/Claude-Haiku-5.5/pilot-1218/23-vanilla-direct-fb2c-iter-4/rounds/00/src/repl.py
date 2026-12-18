"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only

    def _parse(self, line):
        interactive = sys.stdout.isatty()
        if interactive:
            sys.stdout.write("正在解析...")
            sys.stdout.flush()
        try:
            return read(line)
        finally:
            if interactive:
                sys.stdout.write("\r" + " " * len("正在解析...") + "\r")
                sys.stdout.flush()

    def handle(self, line):
        """Process a single input line and print the result."""
        try:
            expr = self._parse(line)
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except Exception as e:
            print(f"运行错误：{type(e).__name__}: {e}")
            return

        if value is None:
            print("错误：表达式中存在未定义的名称")
        else:
            print(value)

    def run(self):
        """Start the interactive loop."""
        mode = "（只读调试模式）" if self.read_only else ""
        print(f"PyCombinator 解释器{mode}，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break

            if not line.strip():
                continue

            try:
                self.handle(line)
            except KeyboardInterrupt:
                print("\n已中断")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
