"""Interactive read-eval-print loop for PyCombinator."""

import sys

from .reader import read
from .expr import global_env, Name, Value


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "> "
        self.read_only_mode = False
        self.history_enabled = False
        try:
            import readline  # noqa: F401  (enables history and line editing)
            self.history_enabled = True
        except ImportError:
            self.history_enabled = False

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D is pressed."""
        mode = "（只读调试模式）" if self.read_only_mode else ""
        print(f"PyCombinator 解释器{mode}。输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n解析已中断，请重新输入。")

    def process(self, line):
        """Read, and (unless in read-only mode) evaluate and print one line."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only_mode:
            print(repr(expr))
            return

        try:
            env = global_env.copy()
            value = expr.eval(env)
        except NameError as e:
            print(f"名称错误: {e}")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归层次过深")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            if isinstance(expr, Name):
                print(f"名称错误: 未定义的名称 '{expr.string}'")
            else:
                print("名称错误: 表达式含有未定义的名称")
            return
        if isinstance(value, Value):
            print(str(value))
        else:
            print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    repl.read_only_mode = "--read" in argv
    repl.run()


if __name__ == "__main__":
    main()
