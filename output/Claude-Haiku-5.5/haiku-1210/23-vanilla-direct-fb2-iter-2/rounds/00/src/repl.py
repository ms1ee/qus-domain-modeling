"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          # interactive evaluation
    python -m src.repl --read   # read-only mode: show repr of parsed expressions
"""

import sys

from .expr import global_env, evaluate
from .reader import read, INCOMPLETE_MESSAGE

try:  # Enables line editing and history for input() where available.
    import readline  # noqa: F401
except ImportError:
    pass


def _format_error(exc) -> str:
    if isinstance(exc, SyntaxError):
        return f"语法错误: {exc}"
    if isinstance(exc, NameError):
        return f"名称错误: {exc}"
    if isinstance(exc, TypeError):
        return f"类型错误: {exc}"
    if isinstance(exc, ZeroDivisionError):
        return f"数学错误: {exc}"
    if isinstance(exc, RecursionError):
        return "递归深度超出限制"
    return f"运行时错误: {exc}"


class REPL:
    """Read-eval-print loop. Constructing it does not start the loop."""

    def __init__(self, read_only=False):
        self.prompt = "> "
        self.continuation_prompt = "... "
        self.read_only = read_only
        self.env = global_env.copy()

    def process(self, source):
        """Parse (and, unless read-only, evaluate) source; return output text."""
        expr = read(source)
        if self.read_only:
            return repr(expr)
        value = evaluate(expr, self.env)
        return str(value)

    def run(self):
        """Run the interactive loop until Ctrl-D or Ctrl-C at the prompt."""
        mode = "只读模式 (显示表达式的 Python 表示)" if self.read_only else "求值模式"
        print(f"PyCombinator 解释器 - {mode}")
        print("输入 Ctrl-D 或 Ctrl-C 退出。")
        pending = ""
        while True:
            prompt = self.continuation_prompt if pending else self.prompt
            try:
                line = input(prompt)
            except (EOFError, KeyboardInterrupt):
                print()
                break

            source = pending + line
            if not source.strip():
                pending = ""
                continue

            try:
                output = self.process(source)
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE_MESSAGE:
                    pending = source + "\n"
                    continue
                print(_format_error(exc))
                pending = ""
                continue
            except KeyboardInterrupt:
                print("\n已中断当前操作")
                pending = ""
                continue
            except Exception as exc:  # noqa: BLE001 - report any runtime error
                print(_format_error(exc))
                pending = ""
                continue
            except RecursionError as exc:
                print(_format_error(exc))
                pending = ""
                continue

            pending = ""
            print(output)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    read_only = "--read" in argv
    unknown = [arg for arg in argv if arg != "--read"]
    if unknown:
        print(f"未知参数: {' '.join(unknown)}", file=sys.stderr)
        return 2
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
