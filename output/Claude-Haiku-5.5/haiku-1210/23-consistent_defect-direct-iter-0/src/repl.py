"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "> "
        self.env = global_env.copy()
        self.read_only = False

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        print("PyCombinator 解释器")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break
            if not line.strip():
                continue
            self.handle_line(line)
        print("再见！")

    def handle_line(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            print("正在解析...", end="\r", flush=True)
            try:
                expr = read(line)
            finally:
                print(" " * 20, end="\r", flush=True)

            if self.read_only:
                print(repr(expr))
                return

            value = expr.eval(self.env)
            if value is None:
                raise NameError("name is not defined")
            print(value)
        except KeyboardInterrupt:
            print("\n已中断当前输入。")
        except SyntaxError as e:
            print(f"语法错误: {e}")
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
        except RecursionError:
            print("运行时错误: 递归层次过深")
        except Exception as e:
            print(f"运行时错误: {e}")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    for arg in argv:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"未知参数: {arg}")
            print("用法: python -m src.repl [--read]")
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
