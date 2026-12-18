"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""

import sys

from src.reader import read
from src.expr import global_env, Value, Function

HELP_TEXT = (
    "PyCombinator 解释器\n"
    "输入表达式并回车即可求值，例如:\n"
    "  add(1, 2)\n"
    "  (lambda x: mul(x, x))(5)\n"
    "  (lambda f: lambda x: f(f)(x))(lambda g: lambda n: n)(3)\n"
    "内置函数: add, sub, mul, truediv, abs, max, min\n"
    "按 Ctrl-C 或 Ctrl-D 退出。"
)


def _setup_history():
    """Enable command-line editing and history if readline is available."""
    try:
        import readline  # noqa: F401
        return True
    except ImportError:
        return False


def format_value(value):
    """Format a runtime value for display."""
    if isinstance(value, Function):
        return str(value)
    return str(value)


class REPL:
    """Read-eval-print loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.isReadOnly = bool(read_only)
        self.mode = "read" if self.isReadOnly else "normal"
        self.historyEnabled = _setup_history()

    def run(self):
        """Start the interactive loop. Returns when the user exits."""
        print(HELP_TEXT)
        if self.isReadOnly:
            print("（只读调试模式：显示表达式的 Python repr 表示）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            if line.strip() in ("exit", "quit"):
                break
            self.handle(line)

    def handle(self, line):
        """Process one line of user input."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        if self.isReadOnly:
            print(repr(expr))
            return
        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            print("\n已中断当前求值")
            return
        except NameError as e:
            print(f"名称错误: {e}")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误 ({type(e).__name__}): {e}")
            return
        if value is None:
            print("名称错误: 未定义的名称")
            return
        print(format_value(value))


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read]")
        return 2
    REPL(read_only="--read" in argv).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
