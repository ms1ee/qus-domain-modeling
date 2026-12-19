"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # normal interactive mode
    python -m src.repl --read     # read-only mode: show repr of parsed expressions
    python -m src.repl --debug    # normal mode, also show parsing status and repr
"""

import sys

from src.reader import read
from src.expr import global_env, Number, PrimitiveFunction, LambdaFunction

try:
    import readline  # noqa: F401  (enables history and line editing when available)
    _HISTORY_AVAILABLE = True
except ImportError:
    _HISTORY_AVAILABLE = False


BANNER = "PyCombinator 解释器。输入表达式后回车执行，Ctrl-C 或 Ctrl-D 退出。"
USAGE = "用法: python -m src.repl [--read] [--debug]"


def format_value(value):
    """Return a readable text for a runtime value."""
    if isinstance(value, Number):
        return str(value)
    if isinstance(value, (PrimitiveFunction, LambdaFunction)):
        return str(value)
    return repr(value)


def format_error(label, exc):
    """Format an error line as: <Chinese label>(<ExceptionName>): <message>."""
    return f"{label}({type(exc).__name__}): {exc}"


class REPL:
    """Interactive environment for PyCombinator."""

    def __init__(self):
        self.mode = "normal"
        self.prompt = "PyCombinator> "
        self.history_enabled = _HISTORY_AVAILABLE
        self.debug = False

    def handle_line(self, line):
        """Process one line of user input and print the result."""
        stripped = line.strip()
        if not stripped:
            return

        if stripped == ":debug":
            self.debug = not self.debug
            state = "开启" if self.debug else "关闭"
            print(f"调试模式已{state}")
            return

        if self.debug:
            print("解析中...")
        try:
            expr = read(stripped)
        except SyntaxError as e:
            print(format_error("语法错误", e))
            return

        if self.mode == "read":
            print(repr(expr))
            return
        if self.debug:
            print(repr(expr))

        try:
            value = expr.eval(global_env.copy())
        except RecursionError as e:
            print(format_error("运行错误", e))
            return
        except TypeError as e:
            print(format_error("类型错误", e))
            return
        except ZeroDivisionError as e:
            print(format_error("运行错误", e))
            return
        except Exception as e:
            print(format_error("运行错误", e))
            return

        if value is None:
            print("运行错误(NameError): 表达式中存在未定义的变量")
            return
        print(format_value(value))

    def run(self):
        """Start the interactive loop."""
        if self.mode != "read":
            print(BANNER)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    for arg in argv:
        if arg == "--read":
            repl.mode = "read"
        elif arg == "--debug":
            repl.debug = True
        elif arg in ("-h", "--help"):
            print(USAGE)
            return 0
        else:
            print(f"无效参数: {arg}")
            print(USAGE)
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
