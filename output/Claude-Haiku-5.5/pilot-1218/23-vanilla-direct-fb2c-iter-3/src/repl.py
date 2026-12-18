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

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def _parse(self, line):
        sys.stdout.write("解析中...\r")
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write(" " * 12 + "\r")
            sys.stdout.flush()

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        try:
            expr = self._parse(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n已中断解析")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断求值")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except ZeroDivisionError as e:
            print(f"数学错误: {e}")
            return
        except RecursionError:
            print("递归错误: 递归深度超出限制")
            return
        except (ArithmeticError, ValueError) as e:
            print(f"数值错误: {e}")
            return
        except Exception as e:
            print(f"运行错误: {e}")
            return

        if value is None:
            names = expr.undefined_names(self.env)
            if names:
                unique = ", ".join(dict.fromkeys(names))
                print(f"错误: 未定义的名称 {unique}")
            else:
                print("错误: 表达式求值失败")
        else:
            print(value)

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})，按 Ctrl-D 或 Ctrl-C 退出。")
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
            self.process(line)
        print("再见！")


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
