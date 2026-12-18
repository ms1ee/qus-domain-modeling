"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables line editing and history when available)
    _HAS_READLINE = True
except ImportError:
    _HAS_READLINE = False


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.read_only = read_only
        self.history_enabled = _HAS_READLINE
        self.prompt = "PyCombinator(read)> " if read_only else "PyCombinator> "
        self.env = global_env.copy()

    def evaluate_line(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError:
            return "运行时错误: 除数不能为零"
        except Exception as e:
            return f"运行时错误: {e}"

        if value is None:
            return "错误: 表达式中存在未定义的名称"
        return str(value)

    def run(self):
        """Run the interactive loop until exit."""
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break

            try:
                message = self.evaluate_line(stripped)
            except KeyboardInterrupt:
                message = "已中断当前操作"
            print(message)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
