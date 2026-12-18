"""Interactive read-eval-print loop for PyCombinator."""

import argparse

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env, Name


class REPL:
    """Interactive environment.

    In normal mode, each input is parsed and evaluated, and the result is printed.
    In read-only mode, each input is parsed and its repr() is printed.
    """

    def __init__(self, read_only=False):
        self.prompt = "PyCombinator> "
        self.read_only = read_only
        self.env = global_env.copy()

    def handle_line(self, line):
        expr = read(line)
        if self.read_only:
            print(repr(expr))
            return
        value = expr.eval(self.env)
        if value is None:
            if isinstance(expr, Name):
                raise NameError(f"名称 '{expr.string}' 未定义")
            raise NameError("变量未定义")
        print(value)

    def run(self):
        mode = "（只读调试模式）" if self.read_only else ""
        print(f"PyCombinator 解释器{mode}，按 Ctrl-D 或 Ctrl-C 退出。")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                self.handle_line(line)
            except KeyboardInterrupt:
                print("\n已中断当前输入的解析或执行。")
            except SyntaxError as exc:
                print(f"语法错误: {exc}")
            except TypeError as exc:
                print(f"类型错误: {exc}")
            except NameError as exc:
                print(f"名称错误: {exc}")
            except ZeroDivisionError:
                print("运行时错误: 除数不能为零")
            except RecursionError:
                print("运行时错误: 递归深度超出限制")
            except Exception as exc:
                print(f"运行时错误: {exc}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示表达式的 Python repr 表示",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
