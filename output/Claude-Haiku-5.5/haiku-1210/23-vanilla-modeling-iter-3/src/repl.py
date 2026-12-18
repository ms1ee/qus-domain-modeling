"""Interactive read-eval-print loop for PyCombinator."""
import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "> "
        self.history = []
        self.read_only = False

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D."""
        print("PyCombinator 解释器 (输入 Ctrl-D 或 Ctrl-C 退出)")
        if self.read_only:
            print("只读模式：显示表达式的 Python 表示形式")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print("\n再见!")
                break
            if not line.strip():
                continue
            self.history.append(line)
            self.handle_line(line)

    def handle_line(self, line):
        """Parse and (unless read-only) evaluate one line of input."""
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n已中断解析")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(global_env.copy())
        except KeyboardInterrupt:
            print("\n已中断执行")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if value is None:
            print("求值失败: 表达式中包含未定义的名称")
        else:
            print(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    repl = REPL()
    for arg in argv:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"无效参数: {arg}。用法: python -m src.repl [--read]")
            return 1
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
