"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:  # pragma: no cover
    readline = None

from src.expr import clear_error, global_env, last_error
from src.reader import read

USAGE = (
    "用法: python -m src.repl [--read]\n"
    "  --read   只读模式：仅解析表达式并显示其 Python 表示 (repr)\n"
)


def _show_status(message):
    """Show a transient status message on stderr (cleared when message is empty)."""
    if message:
        sys.stderr.write(f"\r{message}")
    else:
        sys.stderr.write("\r" + " " * 20 + "\r")
    sys.stderr.flush()


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def _print_banner(self):
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读模式：仅显示表达式的 Python 表示")

    def run(self):
        """Start the interactive loop until the user exits."""
        self._print_banner()
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.process_line(line)

    def process_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            _show_status("正在解析...")
            try:
                expr = read(line)
            finally:
                _show_status("")
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            clear_error()
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except Exception as error:
            print(f"运行错误: {type(error).__name__}: {error}")
            return

        if value is None:
            reason = last_error() or "求值失败"
            print(f"求值错误: {reason}")
        else:
            print(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg in ('--read', '-r'):
            read_only = True
        elif arg in ('-h', '--help'):
            print(USAGE)
            return 0
        else:
            print(f"未知参数: {arg}")
            print(USAGE)
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
