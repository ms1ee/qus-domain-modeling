"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive mode
    python -m src.repl --read   read-only debug mode (shows repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.global_env = global_env

    def run(self):
        """Run the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        mode = "读取模式 (read-only)" if self.read_only else "交互模式 (interactive)"
        print(f"PyCombinator REPL - {mode}")
        print("按 Ctrl-D 或 Ctrl-C 退出 (press Ctrl-D or Ctrl-C to exit)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见! (Goodbye!)")
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断 (Interrupted)")

    def _status(self, text):
        if sys.stdout.isatty():
            sys.stdout.write(text)
            sys.stdout.flush()

    def _clear_status(self, width):
        if sys.stdout.isatty():
            sys.stdout.write("\r" + " " * width + "\r")
            sys.stdout.flush()

    def parse(self, line):
        """Parse a line; return (expr, error_message)."""
        status = "正在解析... (parsing...)"
        self._status(status)
        try:
            return read(line), None
        except SyntaxError as e:
            return None, str(e)
        finally:
            self._clear_status(len(status))

    def evaluate(self, expr):
        """Evaluate an expression; return (value, error_message)."""
        try:
            return expr.eval(self.global_env.copy()), None
        except TypeError as e:
            return None, f"类型错误 (Type error): {e}"
        except ArithmeticError as e:
            return None, f"算术错误 (Arithmetic error): {e}"
        except RecursionError:
            return None, "递归深度超出限制 (Recursion limit exceeded)"
        except Exception as e:
            return None, f"运行时错误 (Runtime error): {e}"

    def process(self, line):
        """Handle one line of user input."""
        expr, error = self.parse(line)
        if error is not None:
            print(f"输入错误 (Syntax error): {error}")
            return
        if self.read_only:
            print(repr(expr))
            return
        value, error = self.evaluate(expr)
        if error is not None:
            print(error)
            return
        if value is None:
            print("求值失败: 存在未定义的名称 (Evaluation failed: undefined name)")
            return
        print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [arg for arg in argv if arg != '--read']
    if unknown:
        print(f"未知参数 (unknown argument): {unknown[0]}")
        print("用法 (usage): python -m src.repl [--read]")
        sys.exit(2)
    sys.setrecursionlimit(5000)
    REPL(read_only='--read' in argv).run()


if __name__ == '__main__':
    main()
