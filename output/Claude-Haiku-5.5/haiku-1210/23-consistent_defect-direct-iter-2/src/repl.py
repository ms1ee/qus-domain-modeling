"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import Name, global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only: bool = False):
        self.prompt = "> "
        self.read_only = read_only

    def process(self, line: str):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        expr = read(line)
        if self.read_only:
            print(repr(expr))
            return
        value = expr.eval(global_env.copy())
        if value is None:
            if isinstance(expr, Name):
                print(f"错误：名称 '{expr.string}' 未定义")
            else:
                print("错误：表达式引用了未定义的名称")
            return
        print(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        if self.read_only:
            print("PyCombinator 只读调试模式：输入表达式将显示其 Python 表示。")
        else:
            print("PyCombinator 解释器。输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入。")
            except SyntaxError as e:
                print(f"语法错误：{e}")
            except NameError as e:
                print(f"名称错误：{e}")
            except TypeError as e:
                print(f"类型错误：{e}")
            except Exception as e:
                print(f"错误：{type(e).__name__}: {e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
