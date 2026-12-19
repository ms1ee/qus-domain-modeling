"""Interactive read-eval-print loop for PyCombinator.

Run with:
    python -m src.repl          interactive mode
    python -m src.repl --read   read-only mode (shows Python repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables command-line editing when available)
except ImportError:
    readline = None

from .expr import evaluate, global_env
from .reader import read

WELCOME = "欢迎使用 PyCombinator 解释器。输入表达式后按回车执行，按 Ctrl-D 或 Ctrl-C 退出。"
USAGE = "用法: python -m src.repl [--read]"


def format_result(value):
    """Format an evaluation result for display."""
    return f"=> {value}"


def format_error(category, message):
    """Format an error message with its category label."""
    return f"[{category}] {message}"


class REPL:
    """The PyCombinator interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()
        self.history = []

    def _record_history(self, line):
        """Keep a history of submitted lines, mirrored into readline when available."""
        self.history.append(line)
        if readline is not None:
            try:
                readline.add_history(line)
            except Exception:  # pragma: no cover - defensive
                pass

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line.

        Returns the formatted text to display for the result or the error.
        """
        self._record_history(line)
        try:
            expr = read(line)
        except SyntaxError as error:
            return format_error("语法错误", str(error))

        if self.read_only:
            return format_result(repr(expr))

        try:
            value = evaluate(expr, self.env)
        except NameError as error:
            return format_error("名称错误", str(error))
        except TypeError as error:
            return format_error("类型错误", str(error))
        except ZeroDivisionError as error:
            return format_error("数学错误", str(error))
        except RecursionError:
            return format_error("运行时错误", "递归深度超出限制")
        except Exception as error:  # pragma: no cover - defensive
            return format_error("运行时错误", str(error))
        return format_result(value)

    def run(self):
        """Run the interactive loop until the user exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"{WELCOME}（{mode}）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作。")
                continue
            print(output)
        print("再见！")


def main(argv=None):
    """Command-line entry point. Returns an exit status."""
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(USAGE)
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
