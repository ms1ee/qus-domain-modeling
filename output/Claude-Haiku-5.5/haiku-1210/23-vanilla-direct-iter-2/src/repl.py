"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

try:  # Enable history and line editing when available.
    import readline  # noqa: F401
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, checked_eval


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                print("再见！")
                break
            if not line.strip():
                continue
            self.process(line)

    def _parse_with_status(self, line):
        status = "正在解析..."
        sys.stdout.write(status)
        sys.stdout.flush()
        try:
            return read(line)
        finally:
            sys.stdout.write("\r" + " " * (len(status) * 2) + "\r")
            sys.stdout.flush()

    def _report_syntax_error(self, err, line):
        print(f"语法错误: {err}")
        text = getattr(err, "text", None) or line
        offset = getattr(err, "offset", None)
        if offset:
            print(text)
            print(" " * (offset - 1) + "^")

    def process(self, line):
        """Parse, evaluate and display the result of one input line."""
        try:
            try:
                expr = self._parse_with_status(line)
            except KeyboardInterrupt:
                print("\n解析已被用户中断")
                return
            except SyntaxError as err:
                self._report_syntax_error(err, line)
                return

            if self.read_only:
                print(repr(expr))
                return

            value = checked_eval(expr, self.env)
            print(value)
        except KeyboardInterrupt:
            print("\n执行已被用户中断")
        except SyntaxError as err:
            self._report_syntax_error(err, line)
        except TypeError as err:
            print(f"类型错误: {err}")
        except NameError as err:
            print(f"名称错误: {err}")
        except ZeroDivisionError as err:
            print(f"运行时错误: 除数为零 ({err})")
        except ValueError as err:
            print(f"数值错误: {err}")
        except RecursionError:
            print("运行时错误: 递归深度超出限制")
        except Exception as err:  # Friendly fallback for unexpected errors.
            print(f"运行时错误: {err}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：输入表达式后显示其 Python repr 表示",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
