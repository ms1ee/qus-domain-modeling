"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None

from src.expr import global_env, last_undefined_name, reset_undefined
from src.reader import read

INCOMPLETE_MESSAGE = "Incomplete expression"


class REPL:
    """Interactive PyCombinator environment.

    Constructing the object does not start the loop; call run() for that.
    """

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})")
        print("按 Ctrl-D 或 Ctrl-C 退出。")
        pending = []
        while True:
            try:
                prompt = self.continuation_prompt if pending else self.prompt
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                break

            if not pending and not line.strip():
                continue
            pending.append(line)
            source = "\n".join(pending)

            try:
                expr = read(source)
            except KeyboardInterrupt:
                print("\n已中断解析")
                pending = []
                continue
            except SyntaxError as e:
                if str(e) == INCOMPLETE_MESSAGE:
                    continue
                print(f"语法错误: {e}")
                pending = []
                continue

            pending = []
            self._process(expr)
        print("再见！")

    def _process(self, expr):
        if self.read_only:
            print(repr(expr))
            return
        reset_undefined()
        try:
            result = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n已中断执行")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("运行错误: 递归层次过深")
            return
        except ArithmeticError as e:
            print(f"数值错误: {e}")
            return
        except ValueError as e:
            print(f"数值错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if result is None:
            name = last_undefined_name()
            if name is not None:
                print(f"错误: 未定义的名称 '{name}'")
            else:
                print("错误: 求值失败")
        else:
            print(result)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == "--read":
            read_only = True
        else:
            print(f"无效参数: '{arg}'")
            print("用法: python -m src.repl [--read]")
            return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
