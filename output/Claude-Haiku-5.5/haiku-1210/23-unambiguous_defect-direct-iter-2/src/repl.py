"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          normal interactive mode
    python -m src.repl --read   read-only mode: show the repr of parsed expressions
"""

import sys

from src.expr import global_env, evaluate
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def start(self):
        """Run the interactive loop until the user exits."""
        self._print_banner()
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
            if line.strip() in ("exit", "quit"):
                print("再见！")
                break
            self.execute(line)

    def execute(self, line):
        """Parse and (unless in read-only mode) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except KeyboardInterrupt:
            print("\n已中断解析")
            return
        except SyntaxError as err:
            self._report_syntax_error(line, err)
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate(expr, self.env)
        except KeyboardInterrupt:
            print("\n已中断求值")
        except RecursionError:
            print("运行时错误: 递归深度超过限制")
        except NameError as err:
            print(f"未定义错误: {err}")
        except TypeError as err:
            print(f"类型错误: {err}")
        except ZeroDivisionError:
            print("数学错误: 除数不能为零")
        except (ArithmeticError, ValueError) as err:
            print(f"数学错误: {err}")
        except Exception as err:
            print(f"运行时错误: {err}")
        else:
            print(value)

    def _report_syntax_error(self, line, err):
        message = str(err)
        if message == "Incomplete expression":
            print("语法错误: 表达式不完整，请检查括号和参数是否齐全")
            return
        print(f"语法错误: {message}")
        position = getattr(err, "position", None)
        if position is not None:
            print(f"  {line}")
            print("  " + " " * position + "^ 此处出错")

    def _print_banner(self):
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"欢迎使用 PyCombinator 解释器（{mode}）")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    read_only = "--read" in args
    REPL(read_only=read_only).start()


if __name__ == "__main__":
    main()
