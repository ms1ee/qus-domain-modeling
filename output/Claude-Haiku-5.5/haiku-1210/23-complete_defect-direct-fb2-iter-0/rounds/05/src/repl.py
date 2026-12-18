"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import Name, Value, global_env


BANNER = "PyCombinator 解释器 (输入 exit 或 quit 退出, 也可使用 Ctrl-D / Ctrl-C 退出)"
READ_BANNER = "PyCombinator 只读调试模式: 仅解析表达式并显示其 repr (输入 exit 退出)"


class REPL:
    """Interactive PyCombinator environment."""

    def __init__(self):
        self.prompt = "PyCombinator> "
        self.env = global_env.copy()

    def run(self, read_only=False):
        """Start the interactive loop. Returns when the user exits."""
        print(READ_BANNER if read_only else BANNER)
        while True:
            try:
                line = input(self.prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break

            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break

            try:
                self.execute(line, read_only)
            except KeyboardInterrupt:
                print("\n已中断")
            except Exception as error:  # last-resort safety net
                print(f"运行时错误: {error}")

    def execute(self, line, read_only=False):
        """Parse and (unless read-only) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return

        if read_only:
            print(repr(expr))
            return

        try:
            value = expr.eval(self.env)
        except NameError as error:
            print(f"未定义的名称: {error}")
            return
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except ZeroDivisionError:
            print("运行时错误: 除数为零")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except KeyboardInterrupt:
            raise
        except Exception as error:
            print(f"运行时错误: {error}")
            return

        if value is None:
            if isinstance(expr, Name):
                print(f"未定义的名称: '{expr.string}'")
            else:
                print("运行时错误: 表达式没有结果")
            return

        print(self.format_value(value))

    @staticmethod
    def format_value(value):
        if isinstance(value, Value):
            return str(value)
        return repr(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL().run(read_only=read_only)


if __name__ == "__main__":
    main()
