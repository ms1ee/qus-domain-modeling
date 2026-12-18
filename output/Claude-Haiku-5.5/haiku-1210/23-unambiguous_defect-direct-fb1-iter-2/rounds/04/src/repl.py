"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing)
except ImportError:
    pass

from src.expr import find_undefined_name, global_env
from src.reader import read


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.read_only = False
        self.env = global_env.copy()
        self.interactive = sys.stdin.isatty()

    def run(self):
        if self.interactive:
            print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
            if self.read_only:
                print("只读调试模式：输入表达式后显示其 Python repr 表示")
        while True:
            try:
                line = input(self.prompt if self.interactive else "")
            except (EOFError, KeyboardInterrupt):
                if self.interactive:
                    print()
                    print("再见！")
                break
            if not line.strip():
                continue
            self.process(line)

    def _status(self, text):
        if self.interactive:
            print(text)

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one input line."""
        self._status("正在解析...")
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except RecursionError:
            print("语法错误: 表达式嵌套过深")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError:
            print("运行时错误: 除数不能为零")
            return
        except (ArithmeticError, ValueError) as e:
            print(f"运行时错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return

        if value is None:
            name = find_undefined_name(expr, self.env)
            if name is not None:
                print(f"错误: 未定义的变量 '{name}'")
            else:
                print("错误: 求值失败")
            return
        print(value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    repl = REPL()
    for arg in args:
        if arg == "--read":
            repl.read_only = True
        else:
            print(f"无效参数: '{arg}'")
            print("用法: python -m src.repl [--read]")
            return 2
    repl.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
