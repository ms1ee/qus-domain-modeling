"""Interactive read-eval-print loop for PyCombinator."""

import sys

try:  # enables history and line editing where available
    import readline  # noqa: F401
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, clear_error, last_error

BANNER = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"
USAGE = "用法: python -m src.repl [--read]"


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, prompt="> ", read_only=False):
        self.prompt = prompt
        self.read_only = read_only

    def process(self, line):
        """Parse and (unless in read-only mode) evaluate one line of input."""
        try:
            expr = read(line)
        except SyntaxError as error:
            print(f"语法错误: {error}")
            return
        except KeyboardInterrupt:
            print("\n解析已被用户中断")
            return

        if self.read_only:
            print(repr(expr))
            return

        clear_error()
        try:
            value = expr.eval(global_env.copy())
        except TypeError as error:
            print(f"类型错误: {error}")
            return
        except ZeroDivisionError as error:
            print(f"算术错误: {error}")
            return
        except RecursionError:
            print("运行错误: 递归深度超出限制")
            return
        except KeyboardInterrupt:
            print("\n求值已被用户中断")
            return
        except Exception as error:  # friendly fallback for any other failure
            print(f"运行错误: {error}")
            return

        if value is None:
            print(f"求值失败: {last_error() or '未知原因'}")
        else:
            print(str(value))

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        mode = "（只读调试模式）" if self.read_only else ""
        print(BANNER + mode)
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.process(line)
            except KeyboardInterrupt:
                print("\n操作已被用户中断")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    read_only = "--read" in args
    unknown = [arg for arg in args if arg != "--read"]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}")
        print(USAGE)
        return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
