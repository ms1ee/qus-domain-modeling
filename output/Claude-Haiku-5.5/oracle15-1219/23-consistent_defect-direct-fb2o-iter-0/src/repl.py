"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import global_env, evaluate


USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """The interactive programming environment."""

    def __init__(self):
        self.prompt = '> '
        self.read_only = False
        self.env = global_env.copy()

    def _setup_history(self):
        try:
            import readline  # noqa: F401  (enables history and line editing)
        except ImportError:
            pass

    def process(self, line):
        """Parse (and, unless in read-only mode, evaluate) one line.

        Returns the text to display.
        """
        expr = read(line)
        if self.read_only:
            return repr(expr)
        value = evaluate(expr, self.env)
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D exits the program."""
        self._setup_history()
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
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
                print(self.process(line))
            except KeyboardInterrupt:
                print("\n已中断当前操作")
            except SyntaxError as e:
                print(f"语法错误: {e}")
            except NameError as e:
                print(f"名称错误: {e}")
            except TypeError as e:
                print(f"类型错误: {e}")
            except ZeroDivisionError as e:
                print(f"数学错误: {e}")
            except RecursionError:
                print("运行错误: 递归深度超出限制")
            except Exception as e:
                print(f"运行错误: {e}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in argv:
        if arg == '--read':
            read_only = True
        else:
            print(f"无效的参数 '{arg}'。{USAGE}")
            return 2
    repl = REPL()
    repl.read_only = read_only
    repl.run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
