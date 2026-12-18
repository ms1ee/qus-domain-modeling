"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import Name, global_env


def _setup_line_editing():
    """Enable command-line editing and history when the readline module is available."""
    try:
        import readline  # noqa: F401
        readline.set_history_length(1000)
    except ImportError:
        pass


def _is_interactive():
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


class REPL:
    """Interactive PyCombinator programming environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits the program."""
        _setup_line_editing()
        interactive = _is_interactive()
        if interactive:
            if self.read_only:
                print("PyCombinator 只读调试模式：输入表达式后将显示其 Python 表示。")
            else:
                print("欢迎使用 PyCombinator 解释器。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt if interactive else "")
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                    print("再见！")
                break
            if not line.strip():
                continue
            try:
                self.execute(line, interactive)
            except KeyboardInterrupt:
                print("\n解析/执行已被用户中断。")

    def execute(self, line, interactive=False):
        """Parse, and (unless in read-only mode) evaluate and print one line of input."""
        try:
            if interactive:
                print("解析中...", file=sys.stderr)
            expr = read(line)
        except SyntaxError as exc:
            print(f"语法错误: {exc}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
            if value is None:
                print(f"错误 (NameError): 未定义的名称 '{expr}'")
                return
            print(self.format_value(value))
        except RecursionError:
            print("错误 (RecursionError): 递归深度超出限制")
        except Exception as exc:  # report any runtime failure to the user
            print(f"错误 ({type(exc).__name__}): {exc}")

    @staticmethod
    def format_value(value):
        """Return the display form of a runtime value."""
        return str(value)


def main(argv=None):
    """Entry point: `python -m src.repl [--read]`."""
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    for arg in argv:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"未知参数: {arg}。用法: python -m src.repl [--read]", file=sys.stderr)
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
