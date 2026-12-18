"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr() of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _show_status(self, text):
        """Show a parsing status indicator on stderr, only when it is a terminal."""
        if sys.stderr.isatty():
            sys.stderr.write(text)
            sys.stderr.flush()

    def _clear_status(self, text):
        if sys.stderr.isatty():
            sys.stderr.write("\r" + " " * len(text) + "\r")
            sys.stderr.flush()

    def _interactive(self):
        return sys.stdin.isatty() and sys.stdout.isatty()

    def _read_line(self):
        """Read one line; the prompt goes to the terminal, or stderr when piped."""
        if self._interactive():
            return input(self.prompt)
        sys.stderr.write(self.prompt)
        sys.stderr.flush()
        return input()

    def _say(self, text, end="\n"):
        """Print informational text to stdout in a terminal, stderr otherwise."""
        stream = sys.stdout if self._interactive() else sys.stderr
        print(text, end=end, file=stream)

    def evaluate(self, line):
        """Parse and (unless in read-only mode) evaluate a line; return output text."""
        status = "正在解析..."
        self._show_status(status)
        try:
            expr = read(line)
        finally:
            self._clear_status(status)

        if self.read_only:
            return repr(expr)

        value = expr.eval(self.env)
        if value is None:
            raise NameError("未定义的名称")
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        if self.read_only:
            self._say("PyCombinator 只读模式：输入表达式后显示其 Python 表示 (repr)。")
        else:
            self._say("PyCombinator 交互环境。按 Ctrl-C 或 Ctrl-D 退出。")

        while True:
            try:
                line = self._read_line()
            except EOFError:
                self._say("")
                break
            except KeyboardInterrupt:
                self._say("")
                break

            if not line.strip():
                continue

            try:
                output = self.evaluate(line)
            except KeyboardInterrupt:
                print("\n操作已中断")
                continue
            except SyntaxError as err:
                print(f"语法错误: {err}")
            except TypeError as err:
                print(f"类型错误: {err}")
            except NameError as err:
                print(f"名称错误: {err}")
            except ZeroDivisionError as err:
                print(f"运算错误: {err}")
            except Exception as err:
                print(f"运行错误 ({type(err).__name__}): {err}")
            else:
                print(output)


def main(argv=None):
    """Entry point for `python -m src.repl`."""
    if argv is None:
        argv = sys.argv[1:]

    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效参数: {arg}。用法: python -m src.repl [--read]")
            return 2

    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
