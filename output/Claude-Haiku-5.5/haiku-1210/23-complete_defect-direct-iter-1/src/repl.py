"""Interactive read-eval-print loop for PyCombinator."""

import argparse

from src.expr import global_env
from src.reader import read

try:
    import readline  # noqa: F401  (enables history and line editing if available)
except ImportError:
    pass


class REPL:
    """Interactive environment for PyCombinator.

    Constructing the object does not start the loop; call run() to start it.
    """

    def __init__(self, read_only: bool = False):
        self.read_only = read_only
        self.prompt = "PyCombinator(read)> " if read_only else "PyCombinator> "

    def process(self, line: str) -> str:
        """Parse and (unless in read-only mode) evaluate a line; return output text."""
        try:
            expr = read(line)
        except SyntaxError as error:
            return f"语法错误: {error}"

        if self.read_only:
            return repr(expr)

        try:
            value = expr.eval(global_env.copy())
        except RecursionError:
            return "运行时错误: 递归深度超出限制"
        except TypeError as error:
            return f"类型错误: {error}"
        except ZeroDivisionError as error:
            return f"数学错误: {error}"
        except Exception as error:
            return f"运行时错误: {error}"

        if value is None:
            return "错误: 表达式包含未定义的名称 (undefined name)"
        return str(value)

    def run(self):
        """Start the interactive loop until Ctrl-C or Ctrl-D."""
        print("PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)")
        while True:
            try:
                line = input(self.prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line.strip():
                continue
            try:
                output = self.process(line)
            except KeyboardInterrupt:
                print("\n已中断解析/执行")
                continue
            print(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator REPL")
    parser.add_argument(
        "--read",
        action="store_true",
        help="read-only mode: display the repr of each parsed expression",
    )
    args = parser.parse_args(argv)
    REPL(read_only=args.read).run()


if __name__ == "__main__":
    main()
