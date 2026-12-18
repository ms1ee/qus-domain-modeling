"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """The interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_mode=False):
        self.prompt = "> "
        self.read_mode = read_mode
        self.env = global_env.copy()

    def run(self):
        """Run the read-eval-print loop until Ctrl-D or Ctrl-C."""
        print("PyCombinator 解释器")
        if self.read_mode:
            print("只读模式：显示表达式的 Python 表示。")
        print("按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)

    def handle_line(self, line):
        """Parse and (unless in read mode) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return
        except Exception as error:
            print(f"解析错误: {error}")
            return

        if self.read_mode:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断")
            return
        except NameError as error:
            print(f"名称错误: {error}")
            return
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except Exception as error:
            print(f"运行错误: {error}")
            return

        if value is None:
            print(f"名称错误: 未定义的名称 {expr.string!r}" if hasattr(expr, "string")
                  else "名称错误: 未定义的名称")
            return
        print(value)


def main(argv=None):
    """Entry point: `python -m src.repl [--read]`."""
    if argv is None:
        argv = sys.argv[1:]
    read_mode = "--read" in argv
    REPL(read_mode=read_mode).run()


if __name__ == "__main__":
    main()
