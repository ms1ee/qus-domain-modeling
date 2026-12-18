"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive mode
    python -m src.repl --read   # read-only debug mode (shows repr of parsed expressions)
"""

import sys

from src.reader import read
from src.expr import global_env

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    readline = None


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = '> '
        self.read_only = read_only
        self.env = global_env.copy()

    def format_value(self, value):
        return str(value)

    def evaluate(self, line):
        """Process one line of input and return the text to display."""
        try:
            expr = read(line)
        except SyntaxError as e:
            return f"语法错误: {e}"
        except KeyboardInterrupt:
            return "解析已被用户中断"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            return "执行已被用户中断"
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except TypeError as e:
            return f"类型错误: {e}"
        except ZeroDivisionError as e:
            return f"数学错误: {e}"
        except (ValueError, OverflowError) as e:
            return f"数值错误: {e}"
        except Exception as e:
            return f"运行时错误: {e}"

        if value is None:
            return "求值失败: 表达式中包含未定义的名称"
        return self.format_value(value)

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
            print(self.evaluate(line))


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    read_only = '--read' in argv
    unknown = [arg for arg in argv if arg != '--read']
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print("用法: python -m src.repl [--read]")
        return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
