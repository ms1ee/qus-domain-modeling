"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl            # interactive environment
    python -m src.repl --read     # read-only mode: show Python repr of expressions
    python -m src.repl --debug    # show Python repr before evaluating
"""

import argparse
import sys

try:  # Enables line editing and history where available.
    import readline  # noqa: F401
except ImportError:
    readline = None

from src.reader import read
from src.expr import global_env, Name, Number, LambdaFunction, PrimitiveFunction

WELCOME = (
    "欢迎使用 PyCombinator 解释器！\n"
    "输入表达式后回车即可求值，输入 :debug 切换调试模式，"
    ":quit 或 :exit 退出，也可按 Ctrl-D / Ctrl-C 退出。"
)


def format_error(label, error):
    """Format an error line with a Chinese label and the Python exception name."""
    return f"{label} [{type(error).__name__}]: {error}"


def format_value(value):
    """Format a runtime value for display in the REPL."""
    if isinstance(value, Number):
        number = value.value
        if isinstance(number, float) and number.is_integer():
            return str(int(number))
        return str(number)
    if isinstance(value, (LambdaFunction, PrimitiveFunction)):
        return str(value)
    return str(value)


class REPL:
    """Read-eval-print loop controller."""

    def __init__(self, read_only=False, debug_mode=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.debug_mode = debug_mode
        self.history_enabled = True
        self.history = []

    def run(self):
        """Start the interactive loop until the user exits."""
        if not self.read_only:
            print(WELCOME)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in (':quit', ':exit'):
                print("再见！")
                break
            if stripped == ':debug':
                self.debug_mode = not self.debug_mode
                state = "开启" if self.debug_mode else "关闭"
                print(f"调试模式已{state}。")
                continue
            self.evaluate_line(stripped)

    def evaluate_line(self, line):
        """Parse and (unless read-only) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as error:
            print(format_error("输入错误", error))
            return
        except KeyboardInterrupt:
            print("\n解析已中断。")
            return

        if self.history_enabled:
            self.history.append(line)

        if self.read_only:
            print(repr(expr))
            return
        if self.debug_mode:
            print(repr(expr))

        try:
            value = self.evaluate(expr)
        except KeyboardInterrupt:
            print("\n执行已中断。")
        except RecursionError as error:
            print(format_error("运行错误: 递归深度超出限制", error))
        except NameError as error:
            print(format_error("未定义错误", error))
        except TypeError as error:
            print(format_error("类型错误", error))
        except ZeroDivisionError as error:
            print(format_error("数学错误: 除数不能为零", error))
        except Exception as error:  # Friendly catch-all for unexpected failures.
            print(format_error("运行错误", error))
        else:
            print(format_value(value))

    def evaluate(self, expr):
        """Evaluate an expression in a copy of the global environment."""
        env = global_env.copy()
        value = expr.eval(env)
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"name '{expr.string}' is not defined")
            raise NameError("expression has no value")
        return value


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 解释器")
    parser.add_argument("--read", action="store_true",
                        help="只读模式：显示表达式的 Python 表示")
    parser.add_argument("--debug", action="store_true",
                        help="调试模式：求值前显示 Python 表示")
    args = parser.parse_args(argv)
    REPL(read_only=args.read, debug_mode=args.debug).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
