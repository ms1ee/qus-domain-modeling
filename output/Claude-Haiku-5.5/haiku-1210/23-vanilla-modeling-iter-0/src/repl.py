"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.expr import global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = '> '
        self.mode = 'normal'
        self.history = []
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D."""
        print("PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）")
        if self.mode == 'read':
            print("只读调试模式：输出表达式的 Python 表示")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.history.append(line)
            self.handle(line)

    def handle(self, line):
        """Parse and (unless in read mode) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("解析已中断")
            return
        except SyntaxError as e:
            print(f"语法错误：{e}")
            return

        if self.mode == 'read':
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("求值已中断")
            return
        except TypeError as e:
            print(f"类型错误：{e}")
            return
        except RecursionError:
            print("运行错误：递归深度超出限制")
            return
        except ZeroDivisionError as e:
            print(f"运行错误：除零错误（{e}）")
            return
        except Exception as e:
            print(f"运行错误：{e}")
            return

        if value is None:
            print("错误：表达式包含未定义的名称，无法求值")
        else:
            print(value)


def main(argv):
    sys.setrecursionlimit(5000)
    repl = REPL()
    if '--read' in argv:
        repl.mode = 'read'
    repl.run()


if __name__ == '__main__':
    main(sys.argv[1:])
