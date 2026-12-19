"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read


_USAGE = (
    "用法: python -m src.repl [--read] [--debug]\n"
    "  --read   只读模式：解析表达式并显示其 Python 表示 (repr)\n"
    "  --debug  调试模式：在求值前显示表达式的 Python 表示\n"
)


class REPL:
    """Command-line interactive environment."""

    def __init__(self, mode="eval", debug_mode=False):
        self.prompt = "> "
        self.mode = mode
        self.history = []
        self.debug_mode = debug_mode

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        print("PyCombinator 解释器")
        if self.mode == "read":
            print("当前为只读模式，将显示表达式的 Python 表示。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")

    def handle_line(self, line):
        """Parse and (unless in read mode) evaluate one line of input."""
        text = line.strip()
        if not text:
            return
        self.history.append(text)

        if self.debug_mode:
            print("[状态] 正在解析...")
        try:
            expr = read(text)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("解析已被用户中断")
            return

        if self.mode == "read":
            print(repr(expr))
            return

        if self.debug_mode:
            print(f"[调试] Python 表示: {expr!r}")

        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            raise
        except Exception as e:
            print(self.format_error(e))
            return

        if value is None:
            name = expr.string if isinstance(expr, Name) else "?"
            print(f"名称错误: 名称 '{name}' 未定义")
            return
        print(value)

    @staticmethod
    def format_error(error):
        """Return a Chinese, human-readable description of a runtime error."""
        if isinstance(error, NameError):
            label = "名称错误"
        elif isinstance(error, TypeError):
            label = "类型错误"
        elif isinstance(error, ZeroDivisionError):
            label = "除零错误"
        elif isinstance(error, RecursionError):
            label = "递归深度超出限制"
            return f"{label}: {error}"
        else:
            label = "运行时错误"
        return f"{label}: {error}"


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    mode = "eval"
    debug_mode = False
    for arg in argv:
        if arg == "--read":
            mode = "read"
        elif arg == "--debug":
            debug_mode = True
        elif arg in ("-h", "--help"):
            print(_USAGE)
            return 0
        else:
            print(f"无效参数: {arg}")
            print(_USAGE)
            return 2
    REPL(mode=mode, debug_mode=debug_mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
