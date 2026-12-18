"""Interactive read-eval-print loop for PyCombinator.

Run with:
    python -m src.repl          interactive mode
    python -m src.repl --read   read-only mode (shows the repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  enables line editing and history when available
except ImportError:
    pass

from src.reader import read
from src.expr import global_env

WELCOME = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self, read_only=False, history_enabled=True):
        self.prompt = "> "
        self.read_only_mode = read_only
        self.history_enabled = history_enabled
        self.env = global_env.copy()
        if self.history_enabled:
            self._setup_history()

    def _setup_history(self):
        try:
            import readline as _rl
            _rl.set_history_length(1000)
        except (ImportError, AttributeError):
            pass

    def evaluate_line(self, line):
        """Parse and (unless read-only) evaluate one line; return the output text."""
        try:
            expr = read(line)
        except SyntaxError as err:
            return f"语法错误: {err}"

        if self.read_only_mode:
            return repr(expr)

        try:
            value = expr.eval(self.env)
            if value is None:
                return "名称错误: 未定义的名称"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except TypeError as err:
            return f"类型错误: {err}"
        except NameError as err:
            return f"名称错误: {err}"
        except Exception as err:
            return f"运行时错误: {err}"
        return str(value)

    def run(self):
        """Start the interactive loop until EOF or Ctrl-C at the prompt."""
        print(WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.evaluate_line(line)
            except KeyboardInterrupt:
                print("\n解析已中断")
                continue
            print(output)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print(USAGE)
        return 2
    read_only = "--read" in argv
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
