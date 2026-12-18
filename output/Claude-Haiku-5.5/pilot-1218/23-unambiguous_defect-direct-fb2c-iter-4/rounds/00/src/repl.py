"""Interactive read-eval-print loop for PyCombinator.

Usage:
    python -m src.repl          interactive mode
    python -m src.repl --read   read-only debug mode (shows repr of parsed expressions)
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.expr import global_env, evaluate
from src.reader import read, INCOMPLETE_MESSAGE

PROMPT = "PyCombinator> "
CONTINUATION_PROMPT = "...        "


def format_error(exc):
    """Return a Chinese-labelled, human-readable description of exception exc."""
    if isinstance(exc, SyntaxError):
        label = "语法错误"
    elif isinstance(exc, NameError):
        label = "名称错误"
    elif isinstance(exc, TypeError):
        label = "类型错误"
    elif isinstance(exc, ZeroDivisionError):
        label = "除零错误"
    elif isinstance(exc, RecursionError):
        label = "递归深度超出限制"
    elif isinstance(exc, OverflowError):
        label = "数值溢出"
    elif isinstance(exc, ValueError):
        label = "数值错误"
    else:
        label = "运行时错误"
    return f"{label}: {exc}"


class REPL:
    """Interactive environment. Constructing it does not start the loop; call run()."""

    def __init__(self, read_only=False):
        self.prompt = PROMPT
        self.read_only = read_only
        self.env = global_env.copy()

    def run(self):
        """Run the interactive loop until the user exits with Ctrl-D or Ctrl-C."""
        print("欢迎使用 PyCombinator 解释器。输入表达式后回车执行。")
        print("按 Ctrl-D 或 Ctrl-C（在空闲提示符下）退出；计算过程中按 Ctrl-C 可中断当前操作。")
        if self.read_only:
            print("当前为只读调试模式：仅显示输入表达式的 Python repr。")

        pending = []
        while True:
            prompt = CONTINUATION_PROMPT if pending else self.prompt
            try:
                line = input(prompt)
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                if pending:
                    pending = []
                    print("已取消当前输入")
                    continue
                break

            if not pending and not line.strip():
                continue

            pending.append(line)
            source = "\n".join(pending)

            try:
                expr = read(source)
            except SyntaxError as exc:
                if str(exc) == INCOMPLETE_MESSAGE:
                    # Input is not complete yet; keep reading continuation lines.
                    continue
                pending = []
                print(format_error(exc))
                continue
            except KeyboardInterrupt:
                pending = []
                print("\n已中断解析")
                continue
            except RecursionError as exc:
                pending = []
                print(format_error(exc))
                continue

            pending = []
            self._execute(expr)

    def _execute(self, expr):
        """Evaluate (or, in read-only mode, display the repr of) a parsed expression."""
        if self.read_only:
            print(repr(expr))
            return
        try:
            value = evaluate(expr, self.env)
            print(value)
        except KeyboardInterrupt:
            print("\n已中断计算")
        except Exception as exc:
            print(format_error(exc))


def main(argv=None):
    """Entry point. Returns a process exit status."""
    if argv is None:
        argv = sys.argv[1:]
    read_only = False
    for arg in argv:
        if arg == '--read':
            read_only = True
        else:
            print(f"无效参数: {arg}。用法: python -m src.repl [--read]")
            return 2
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))
    REPL(read_only=read_only).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
