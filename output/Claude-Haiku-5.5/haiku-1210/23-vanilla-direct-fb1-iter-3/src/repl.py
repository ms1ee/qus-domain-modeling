"""Interactive read-eval-print loop for PyCombinator."""
import sys

from src.reader import read
from src.expr import global_env, undefined_name

WELCOME = "PyCombinator 解释器（输入 exit 或按 Ctrl-D / Ctrl-C 退出）"


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "> "
        self.read_only = False
        self.env = global_env.copy()

    def _setup_readline(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

    def run(self):
        """Start the interactive loop."""
        self._setup_readline()
        print(WELCOME)
        if self.read_only:
            print("已进入只读调试模式：将显示表达式的 Python 表示。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break
            self.process(stripped)

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        print("正在解析...")
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as e:
            message = str(e)
            if message == "Incomplete expression":
                message = "表达式不完整"
            print(f"语法错误：{message}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n计算已被用户中断")
            return
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except Exception as e:
            print(f"运行时错误：{type(e).__name__}: {e}")
            return

        if value is None:
            name = undefined_name(expr, self.env)
            if name is not None:
                print(f"未定义的名称：'{name}'")
            else:
                print("求值失败：表达式无法计算")
            return
        print(value)


def main(argv=None):
    """Entry point for `python -m src.repl [--read]`."""
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    if "--read" in args:
        repl.read_only = True
    try:
        repl.run()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
