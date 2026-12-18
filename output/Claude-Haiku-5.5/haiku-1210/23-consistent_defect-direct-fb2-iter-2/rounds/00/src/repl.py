"""Interactive read-eval-print loop for PyCombinator."""

import sys

from .expr import Number, checked_eval, global_env
from .reader import read

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:
    pass


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C exits the program."""
        self._print_banner()
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                print("再见！")
                break
            except KeyboardInterrupt:
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            try:
                self.handle(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入。")

    def handle(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            self._status("正在解析...")
            expr = read(line)
            self._clear_status()
        except SyntaxError as e:
            self._clear_status()
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = checked_eval(expr, self.env)
        except KeyboardInterrupt:
            print("\n已中断执行。")
            return
        except RecursionError:
            print("运行时错误 [RecursionError]: 递归深度过深")
            return
        except Exception as e:  # Report any evaluation failure to the user.
            print(f"运行时错误 [{type(e).__name__}]: {e}")
            return
        print(self._format_value(value))

    @staticmethod
    def _format_value(value):
        if isinstance(value, Number):
            return str(value)
        return str(value)

    def _status(self, message):
        sys.stdout.write(message + "\r")
        sys.stdout.flush()

    def _clear_status(self):
        sys.stdout.write(" " * 16 + "\r")
        sys.stdout.flush()

    def _print_banner(self):
        mode = "（只读调试模式）" if self.read_only else ""
        print(f"PyCombinator 解释器{mode}")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    read_only = "--read" in argv
    unknown = [a for a in argv if a != "--read"]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}", file=sys.stderr)
        print("用法: python -m src.repl [--read]", file=sys.stderr)
        return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
