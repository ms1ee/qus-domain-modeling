"""Interactive read-eval-print loop for PyCombinator."""

import argparse
import sys

from src.expr import eval_expr, global_env
from src.reader import INCOMPLETE, read

WELCOME = "PyCombinator 解释器 (按 Ctrl-D 或 Ctrl-C 退出)"


def format_error(exc):
    """Format an exception as a Chinese-prefixed, human-readable message."""
    if isinstance(exc, SyntaxError):
        return f"语法错误: {exc}"
    if isinstance(exc, NameError):
        return f"未定义的名称: {exc}"
    if isinstance(exc, TypeError):
        return f"类型错误: {exc}"
    if isinstance(exc, ZeroDivisionError):
        return f"数学错误: {exc}"
    if isinstance(exc, RecursionError):
        return "递归深度超出限制"
    return f"运行时错误: {exc}"


def _setup_line_editing():
    """Enable history and line editing when the readline module is available."""
    try:
        import readline  # noqa: F401
    except ImportError:
        pass


class REPL:
    """Interactive environment. Constructing it does not start the loop."""

    def __init__(self, read_mode=False):
        self.read_mode = read_mode
        self.prompt = "PyCombinator[read]> " if read_mode else "PyCombinator> "
        self.continuation_prompt = "...              "
        self.env = global_env.copy()

    def _parse(self, source):
        """Parse the source while showing a status indicator."""
        print("\r解析中...", end="", flush=True)
        try:
            return read(source)
        finally:
            print("\r" + " " * 12 + "\r", end="", flush=True)

    def _evaluate(self, expr):
        """Evaluate an expression and print the result or an error."""
        try:
            value = eval_expr(expr, self.env)
        except KeyboardInterrupt:
            print("\n计算已中断")
            return
        except Exception as exc:
            print(format_error(exc))
            return
        if value is None:
            print("未定义的名称: 表达式中引用了未绑定的名称")
            return
        print(value)

    def run(self):
        """Run the interactive loop until Ctrl-C or Ctrl-D."""
        _setup_line_editing()
        print(WELCOME)
        pending = []
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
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
                expr = self._parse(source)
            except KeyboardInterrupt:
                print("\n解析已取消")
                pending = []
                continue
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE:
                    continue
                print(format_error(exc))
                pending = []
                continue

            pending = []
            if self.read_mode:
                print(repr(expr))
            else:
                self._evaluate(expr)
        print("再见！")


def main(argv=None):
    parser = argparse.ArgumentParser(description="PyCombinator 交互式解释器")
    parser.add_argument(
        "--read",
        action="store_true",
        help="只读调试模式：显示输入表达式的 Python repr，不执行求值",
    )
    args = parser.parse_args(argv)
    REPL(read_mode=args.read).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
