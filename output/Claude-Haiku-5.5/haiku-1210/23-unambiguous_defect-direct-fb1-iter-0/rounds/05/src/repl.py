"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # Enables history and line editing where available.
    import readline  # noqa: F401
except ImportError:
    pass

from src.expr import global_env
from src.reader import read

BANNER = (
    "欢迎使用 PyCombinator 解释器。输入表达式后回车执行，"
    "按 Ctrl-D 或 Ctrl-C 退出。"
)
USAGE = "用法: python -m src.repl [--read]\n  --read  只读调试模式：显示表达式的 repr 表示"


class REPL:
    """Interactive PyCombinator environment.

    Constructing the object does not start the loop; call run().
    """

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C is pressed."""
        if self.read_only:
            # Debug mode: keep stdout limited to the repr of each expression.
            while True:
                try:
                    sys.stderr.write(self.prompt)
                    sys.stderr.flush()
                    line = input()
                except (EOFError, KeyboardInterrupt):
                    break
                if not line.strip():
                    continue
                self.process(line)
            return

        print(BANNER)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.process(line)
        print("再见！")

    def process(self, line):
        """Parse, evaluate and display one line of input."""
        try:
            if not self.read_only:
                print("正在解析...")
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n已中断解析。")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            print("\n已中断执行。")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误: {type(e).__name__}: {e}")
            return

        if value is None:
            names = list(dict.fromkeys(expr.unbound(global_env)))
            if names:
                print(f"未定义的名称: {', '.join(names)}")
            else:
                print("未定义的名称")
        else:
            print(value)


def main(argv=None):
    """Command-line entry point."""
    if argv is None:
        argv = sys.argv
    repl = REPL()
    for arg in argv[1:]:
        if arg == "--read":
            repl.read_only = True
        else:
            print(USAGE)
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
