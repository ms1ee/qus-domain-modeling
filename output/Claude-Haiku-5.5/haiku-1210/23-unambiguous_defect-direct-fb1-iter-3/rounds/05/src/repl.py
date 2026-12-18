"""Interactive read-eval-print loop for PyCombinator.

Run with ``python -m src.repl`` or ``python -m src.repl --read`` (read-only
mode, which prints the repr of each parsed expression instead of evaluating it).
"""

import sys

try:
    import readline  # noqa: F401  (enables history and line editing when available)
except ImportError:
    pass

from src.reader import read
from src.expr import global_env


class _ParseInterrupted(Exception):
    """Raised when the user interrupts parsing with Ctrl-C."""


def _is_interactive():
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        return False


class REPL:
    """The interactive environment."""

    def __init__(self, read_mode=False):
        self.prompt = "PyCombinator> "
        self.continuation_prompt = "...        "
        self.read_mode = read_mode
        self.env = global_env.copy()

    def run(self):
        """Start the interactive loop. Ctrl-D or Ctrl-C at the prompt exits."""
        interactive = _is_interactive()
        if interactive:
            self._print_banner()
        while True:
            try:
                expr = self._read_expression(interactive)
            except (EOFError, KeyboardInterrupt):
                if interactive:
                    print()
                break
            except _ParseInterrupted:
                if interactive:
                    print("解析已被中断。")
                continue
            if expr is None:
                continue
            print(self.execute(expr))

    def _print_banner(self):
        mode = "只读调试模式" if self.read_mode else "求值模式"
        print(f"PyCombinator 解释器 ({mode})")
        print("输入表达式后回车执行，按 Ctrl-D 或 Ctrl-C 退出。")

    def _read_expression(self, interactive=True):
        """Read (possibly multi-line) input and return the parsed Expr.

        Returns None for blank input. Syntax errors are reported here and
        also result in None. If input ends inside an unfinished expression,
        the error is reported before EOFError is re-raised.
        """
        lines = []
        prompt = self.prompt if interactive else ""
        while True:
            try:
                line = input(prompt)
            except EOFError:
                if lines:
                    print("语法错误: Incomplete expression")
                raise
            if not lines and not line.strip():
                return None
            lines.append(line)
            text = "\n".join(lines)
            try:
                return self._parse(text, interactive)
            except SyntaxError as e:
                if str(e) == "Incomplete expression":
                    prompt = self.continuation_prompt if interactive else ""
                    continue
                print(f"语法错误: {e}")
                return None

    def _parse(self, text, interactive=True):
        """Parse text, showing a parsing status indicator when interactive."""
        if interactive:
            sys.stdout.write("正在解析...")
            sys.stdout.flush()
        try:
            return read(text)
        except KeyboardInterrupt:
            raise _ParseInterrupted() from None
        finally:
            if interactive:
                sys.stdout.write("\r" + " " * 20 + "\r")
                sys.stdout.flush()

    def execute(self, expr):
        """Evaluate expr and return the text to display."""
        if self.read_mode:
            return repr(expr)
        try:
            value = expr.eval(self.env)
        except KeyboardInterrupt:
            return "求值已被中断。"
        except RecursionError:
            return "运行错误: 递归深度超出限制。"
        except TypeError as e:
            return f"类型错误: {e}"
        except (ValueError, ZeroDivisionError, OverflowError, ArithmeticError) as e:
            return f"运行错误: {e}"
        if value is None:
            return "运行错误: 表达式中包含未定义的名称。"
        return str(value)


def main(argv=None):
    """Entry point. Returns the process exit status."""
    args = list(sys.argv[1:] if argv is None else argv)
    read_mode = False
    for arg in args:
        if arg == "--read":
            read_mode = True
        else:
            print(f"无效参数: {arg}\n用法: python -m src.repl [--read]")
            return 2
    REPL(read_mode=read_mode).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
