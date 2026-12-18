"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive evaluation
    python -m src.repl --read   read-only mode: show the repr of each parsed expression
"""

import sys

from src.expr import global_env, undefined_error
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

BANNER = "PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）"
READ_FLAG = "--read"
USAGE = "用法：python -m src.repl [--read]"


class REPL:
    """Interactive environment. Constructing it does not start the loop; call run()."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        mode = "调试模式（只读，显示表达式的 repr）" if self.read_only else "交互模式"
        print(f"{BANNER}")
        print(f"当前模式：{mode}")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.process(line)
        print("再见！")

    def process(self, line):
        """Parse and (unless read-only) evaluate one line, printing the outcome."""
        try:
            expr = read(line)
            if self.read_only:
                print(repr(expr))
                return
            value = expr.eval(self.env)
            if value is None:
                raise undefined_error(expr)
            print(value)
        except KeyboardInterrupt:
            print("\n已中断当前输入的解析或执行")
        except SyntaxError as e:
            print(f"语法错误：{e}")
        except NameError as e:
            print(f"名称错误：{e}")
        except TypeError as e:
            print(f"类型错误：{e}")
        except RecursionError:
            print("递归深度超出限制")
        except Exception as e:
            print(f"运行错误：{e}")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    read_only = False
    for arg in args:
        if arg == READ_FLAG:
            read_only = True
        else:
            print(f"未知参数：{arg}。{USAGE}")
            return 2
    try:
        REPL(read_only=read_only).run()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
