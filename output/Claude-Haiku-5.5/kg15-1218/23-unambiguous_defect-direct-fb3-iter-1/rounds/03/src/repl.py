"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive environment
    python -m src.repl --read   # read-only debug mode (shows Python repr of parsed expressions)
"""

import argparse

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, find_undefined_name


class REPL:
    """Prompt-based interactive environment."""

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def handle(self, line):
        """Parse and (unless in read-only mode) evaluate one line. Returns output text."""
        print("解析中...", flush=True)
        if self.read_only:
            return repr(read(line))

        expr = read(line)
        value = expr.eval(self.env)
        if value is None:
            name = find_undefined_name(expr, self.env)
            if name is not None:
                raise NameError(f"name '{name}' is not defined")
            raise NameError("evaluation failed: undefined name")
        return str(value)

    def run(self):
        """Start the interactive loop. Ctrl-C or Ctrl-D at the prompt exits."""
        mode = "只读调试模式" if self.read_only else "交互模式"
        print(f"PyCombinator 解释器 ({mode})。按 Ctrl-D 或 Ctrl-C 退出。")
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

            try:
                output = self.handle(line)
            except KeyboardInterrupt:
                print("\n已中断当前操作")
            except SyntaxError as e:
                print(f"语法错误：{e}")
            except NameError as e:
                print(f"名称错误：{e}")
            except TypeError as e:
                print(f"类型错误：{e}")
            except RecursionError:
                print("递归错误：递归深度超出限制")
            except Exception as e:
                print(f"运行错误：{e}")
            else:
                print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示输入表达式的 Python repr 表示",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
