"""Interactive read-eval-print loop for PyCombinator."""

import sys

from src.reader import read
from src.expr import Value, evaluate_checked, global_env

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass


class REPL:
    """The interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        print("PyCombinator 解释器（输入 exit 退出，或按 Ctrl-D / Ctrl-C 退出）")
        if self.read_only:
            print("只读调试模式：仅显示表达式的 repr 结果")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            stripped = line.strip()
            if not stripped:
                continue
            if stripped in ("exit", "quit"):
                break
            self.process(stripped)
        print("再见！")

    def process(self, line):
        """Parse and (unless read-only) evaluate one line, printing the result."""
        try:
            expr = read(line)
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            value = evaluate_checked(expr, self.env)
            print(self.format_value(value))
        except KeyboardInterrupt:
            print("\n执行已被用户中断")
        except NameError as e:
            print(f"未定义错误: {e}")
        except TypeError as e:
            print(f"类型错误: {e}")
        except ZeroDivisionError:
            print("数学错误: 除数不能为零")
        except RecursionError:
            print("运行错误: 递归深度超出限制")
        except Exception as e:
            print(f"运行错误: {e}")

    @staticmethod
    def format_value(value):
        if isinstance(value, Value):
            return str(value)
        return repr(value)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = "--read" in argv
    REPL(read_only=read_only).run()


if __name__ == "__main__":
    main()
