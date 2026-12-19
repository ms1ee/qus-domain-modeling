"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


USAGE = "用法: python -m src.repl [--read] [--debug]"


class REPL:
    """The interactive PyCombinator environment."""

    def __init__(self, read_only=False, debug=False):
        self.prompt = "PyCombinator> "
        self.read_only_mode = read_only
        self.debug_mode = debug
        self.history_records = []

    def run(self):
        """Run the main loop until Ctrl-C or Ctrl-D."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only_mode:
            print("只读模式: 仅显示表达式的 Python 表示")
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
            self.history_records.append(line)
            self.process(line)

    def process(self, source):
        """Parse and (unless read-only) evaluate one line of input."""
        try:
            if self.debug_mode:
                print("正在解析...")
            expr = read(source)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n解析已中断")
            return

        if self.debug_mode or self.read_only_mode:
            print(f"Python 表示: {expr!r}")
        if self.read_only_mode:
            return

        try:
            value = expr.eval(global_env.copy())
            if value is None:
                print("求值错误: 未定义的名称")
            else:
                print(value)
        except KeyboardInterrupt:
            print("\n求值已中断")
        except NameError as e:
            print(f"名称错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
        except RecursionError:
            print("递归错误: 递归深度超过限制")
        except Exception as e:
            print(f"求值错误: {e}")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    unknown = [a for a in args if a not in ('--read', '--debug')]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print(USAGE)
        return 1
    read_only = '--read' in args
    debug = '--debug' in args
    sys.setrecursionlimit(10000)
    REPL(read_only=read_only, debug=debug).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
