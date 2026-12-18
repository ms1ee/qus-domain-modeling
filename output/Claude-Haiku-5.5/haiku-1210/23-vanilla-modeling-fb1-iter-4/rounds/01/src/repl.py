"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show the Python repr of parsed expressions
"""

import re
import sys

from src.reader import read
from src.expr import global_env, Number

_ASSIGN_RE = re.compile(r'^\s*([A-Za-z_][A-Za-z_0-9]*)\s*=(?!=)\s*(.*)$')


class REPL:
    """Command-line interactive environment."""

    def __init__(self, read_only: bool = False):
        self.prompt = '> '
        self.readOnlyMode = read_only
        self.history = []
        self.env = global_env.copy()

    def _setup_readline(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

    def _run(self, text):
        """Parse and evaluate text, returning the resulting value."""
        expr = read(text)
        value = expr.eval(self.env)
        if value is None:
            raise NameError("未定义的变量")
        return value

    def process(self, line):
        """Process one line of input and return the text to display."""
        text = line.strip()
        if not text:
            return "输入为空，请输入表达式。"

        if self.readOnlyMode:
            try:
                return repr(read(text))
            except SyntaxError as e:
                return f"语法错误: {e}"

        try:
            match = _ASSIGN_RE.match(text)
            if match and match.group(1) != 'lambda':
                name, body = match.group(1), match.group(2)
                value = self._run(body)
                self.env[name] = value
            else:
                value = self._run(text)
            return str(value)
        except SyntaxError as e:
            return f"语法错误: {e}"
        except NameError as e:
            return f"运行时错误: {e}"
        except TypeError as e:
            return f"类型错误: {e}"
        except Exception as e:  # ZeroDivisionError, OverflowError, ValueError, ...
            return f"运行时错误: {type(e).__name__}: {e}"

    def run(self):
        """Start the interactive loop. Ctrl-C and Ctrl-D exit the program."""
        self._setup_readline()
        mode = "（只读调试模式）" if self.readOnlyMode else ""
        print(f"PyCombinator 解释器{mode}，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                print("输入为空，请输入表达式。")
                continue
            self.history.append(line)
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print()
                print("再见！")
                break
            print(output)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = False
    for arg in args:
        if arg == '--read':
            read_only = True
        else:
            print(f"无效参数: {arg}。可用参数: --read")
            sys.exit(2)
    REPL(read_only=read_only).run()


if __name__ == '__main__':
    main()
