"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl           # interactive evaluation
    python -m src.repl --read    # read-only mode, shows repr of parsed expressions
"""

import sys

from src.reader import read
from src.expr import global_env, find_undefined


WELCOME = "PyCombinator 解释器 (输入表达式后回车执行，Ctrl-D 或 Ctrl-C 退出)"


class REPL:
    """Read-eval-print loop."""

    def __init__(self, read_only=False):
        self.prompt = "PyC> "
        self.read_only = read_only
        self.env = global_env.copy()
        self.history = []

    def run(self):
        """Start the interactive loop. Exits on EOF or Ctrl-C."""
        mode = "（只读调试模式）" if self.read_only else ""
        print(WELCOME + mode)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            self.history.append(line)
            self.process(line)
        print("再见！")

    def process(self, line):
        """Parse and evaluate one line of input, printing the outcome."""
        try:
            print("解析中...", file=sys.stderr, flush=True)
            expr = read(line)
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return
        except SyntaxError as e:
            print(f"语法错误: {e}")
            return

        if self.read_only:
            print(repr(expr))
            return

        try:
            result = expr.eval(self.env)
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except TypeError as e:
            print(f"类型错误: {e}")
            return
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
            return
        except ArithmeticError as e:
            print(f"数学错误: {e}")
            return
        except ValueError as e:
            print(f"数值错误: {e}")
            return
        except Exception as e:
            print(f"运行时错误: {e}")
            return

        if result is None:
            names = find_undefined(expr, self.env)
            if names:
                print("未定义的名称: " + ", ".join(names))
            else:
                print("求值失败: 表达式结果无效")
            return
        print(result)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print(f"无效参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read]")
        return 2
    try:
        import readline  # noqa: F401  (enables history and line editing)
    except ImportError:
        pass
    REPL(read_only="--read" in argv).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
