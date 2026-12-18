"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""
import sys

try:
    import readline  # noqa: F401  enables history and line editing when available
except ImportError:
    pass

from src.expr import clear_error, get_error, global_env
from src.reader import read

WELCOME = "PyCombinator 解释器（按 Ctrl-D 或 Ctrl-C 退出）"
USAGE = "用法：python -m src.repl [--read]"


class REPL:
    """Read-eval-print loop."""

    def __init__(self, read_only: bool = False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def _process(self, line):
        expr = read(line)
        if self.read_only:
            return repr(expr)
        clear_error()
        value = expr.eval(self.env)
        if value is None:
            reason = get_error() or "求值失败"
            return f"错误：{reason}"
        return str(value)

    def evaluate(self, line: str) -> str:
        """Parse and (unless read-only) evaluate one line, returning the output text."""
        try:
            return self._process(line)
        except KeyboardInterrupt:
            return "已中断"
        except SyntaxError as e:
            return f"语法错误：{e}"
        except RecursionError:
            return "运行时错误：递归深度超出限制"
        except TypeError as e:
            return f"类型错误：{e}"
        except ZeroDivisionError:
            return "数学错误：除数为零"
        except (ValueError, OverflowError) as e:
            return f"数值错误：{e}"
        except Exception as e:
            return f"运行时错误：{e}"

    def start(self):
        """Run the interactive loop until the user exits."""
        print(WELCOME)
        if self.read_only:
            print("（只读模式：显示解析后表达式的 repr）")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            print(self.evaluate(line))
        print("再见！")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = False
    for arg in args:
        if arg == "--read":
            read_only = True
        else:
            print(f"未知参数：{arg}")
            print(USAGE)
            return 2
    REPL(read_only=read_only).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
