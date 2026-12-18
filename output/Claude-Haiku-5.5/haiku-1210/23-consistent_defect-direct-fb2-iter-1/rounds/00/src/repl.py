"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.expr import global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D."""
        if self.read_only:
            print("PyCombinator 只读调试模式 (输入表达式查看其 repr，Ctrl-D 退出)")
        else:
            print("PyCombinator 解释器 (Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见!")
                break
            if not line.strip():
                continue
            self.handle_line(line)

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing results."""
        try:
            sys.stderr.write("解析中...\n")
            sys.stderr.flush()
            expr = read(line)
            if self.read_only:
                print(repr(expr))
                return
            value = expr.eval(self.env)
            if value is None:
                print("错误: 表达式中含有未定义的名称")
                return
            print(value)
        except KeyboardInterrupt:
            print("\n已中断")
        except SyntaxError as e:
            print(f"语法错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except Exception as e:
            print(f"运行错误: {type(e).__name__}: {e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    sys.setrecursionlimit(10000)
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
